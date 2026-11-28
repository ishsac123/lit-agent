#!/usr/bin/env python3
"""Tools for the weekly literature agent.

The model (Claude, running in Claude Code as the harness) calls these as shell
commands. Each returns JSON on stdout so the result can join the model's context.

Commands
  feed    --tier core|broad|all --since YYYY-MM-DD --until YYYY-MM-DD
          New journal articles registered in Crossref in the window (journal list
          in memory/journals.json). Fixed backbone: run every week.
  nber    --since --until          New NBER working papers (Crossref prefix 10.3386).
  search  --query "..." --since --until [--n 25]
          OpenAlex keyword search across all journals (agent-chosen topic searches).
  abstract --doi DOI               Abstract + metadata from OpenAlex (falls back to Crossref).
  fulltext --doi DOI               Open-access Results section via Europe PMC (when abstract lacks results).
  related --doi DOI                What the paper cites and who cites it (OpenAlex).
  seen    --doi DOI                Is this DOI already in the paper log? (episodic memory)
  log     --file decisions.json    Append decisions to memory/paper_log.csv.

Every call is also written to runs/<date>-calls.jsonl so each run has a trace.
"""
import argparse, csv, datetime, json, os, re, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEM = os.path.join(ROOT, "memory")
LOG = os.path.join(MEM, "paper_log.csv")
LOG_FIELDS = ["run_date", "week_start", "week_end", "doi", "title", "journal", "source_route",
              "tier", "topics", "decision", "reason", "ishika_mark", "ishika_note"]
UA = {"User-Agent": "lit-agent-class-project/0.1"}


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except Exception as e:  # harness-level retry, then report the failure
            if i == tries - 1:
                return {"error": str(e), "url": url}
            time.sleep(2 * (i + 1))


def trace(cmd, args, n):
    os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
    p = os.path.join(ROOT, "runs", f"{datetime.date.today()}-calls.jsonl")
    with open(p, "a") as f:
        f.write(json.dumps({"t": datetime.datetime.now().isoformat(timespec="seconds"),
                            "cmd": cmd, "args": args, "n_results": n}) + "\n")


def clean(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()


def norm_doi(d):
    return (d or "").lower().replace("https://doi.org/", "").strip()


def crossref_item(x, journal=None, tier=None, route="feed"):
    return {"doi": norm_doi(x.get("DOI")), "title": clean((x.get("title") or [""])[0]),
            "journal": journal or (x.get("container-title") or ["NBER Working Paper"])[0],
            "tier": tier, "route": route, "type": x.get("type"),
            "registered": x.get("created", {}).get("date-time", "")[:10],
            "authors": [f"{a.get('given','')} {a.get('family','')}".strip() for a in x.get("author", [])][:6],
            "abstract": clean(x.get("abstract"))[:1500]}


SKIP_TITLES = re.compile(r"^(erratum|correction|corrigendum|retraction|issue information|"
                         r"front matter|back matter|table of contents|editorial board|in this issue)", re.I)


def cmd_feed(a):
    journals = json.load(open(os.path.join(MEM, "journals.json")))
    out, seen = [], set()
    for j in journals:
        if a.tier != "all" and j["tier"] != a.tier:
            continue
        for issn in j["issn"]:
            url = (f"https://api.crossref.org/journals/{issn}/works?filter=from-created-date:{a.since},"
                   f"until-created-date:{a.until}&rows=200&select=DOI,title,created,author,abstract,type,container-title")
            d = get(url)
            for x in d.get("message", {}).get("items", []):
                it = crossref_item(x, j["name"], j["tier"])
                if it["doi"] in seen or not it["title"] or SKIP_TITLES.match(it["title"]):
                    continue
                seen.add(it["doi"]); out.append(it)
    trace("feed", vars(a), len(out))
    print(json.dumps(out, indent=1))


def cmd_nber(a):
    url = (f"https://api.crossref.org/prefixes/10.3386/works?filter=from-created-date:{a.since},"
           f"until-created-date:{a.until}&rows=200&select=DOI,title,created,author,abstract,type")
    d = get(url)
    out = [crossref_item(x, "NBER Working Paper", "broad", "nber") for x in d.get("message", {}).get("items", [])]
    trace("nber", vars(a), len(out))
    print(json.dumps(out, indent=1))


def inv_to_text(inv):
    if not inv:
        return ""
    pos = [(p, w) for w, ps in inv.items() for p in ps]
    return " ".join(w for _, w in sorted(pos))


def oa_item(w, route):
    loc = (w.get("primary_location") or {}).get("source") or {}
    return {"doi": norm_doi(w.get("doi")), "title": w.get("title"), "journal": loc.get("display_name"),
            "route": route, "publication_date": w.get("publication_date"),
            "cited_by": w.get("cited_by_count"),
            "authors": [x["author"]["display_name"] for x in w.get("authorships", [])][:6],
            "abstract": inv_to_text(w.get("abstract_inverted_index"))[:1500]}


def cmd_search(a):
    # Rule approved by Ishika 2026-11-28: exact phrases; English; health and social science only.
    query = a.query if '"' in a.query else f'"{a.query}"'
    q = urllib.parse.quote(query)
    url = (f"https://api.openalex.org/works?filter=title_and_abstract.search:{q},from_publication_date:{a.since},"
           f"to_publication_date:{a.until},type:article,language:en,primary_topic.domain.id:2|4,"
           f"primary_location.source.type:journal&per_page={a.n}"
           "&select=doi,title,publication_date,primary_location,authorships,abstract_inverted_index,cited_by_count")
    d = get(url)
    out = [oa_item(w, f"search:{a.query}") for w in d.get("results", [])]
    trace("search", vars(a), len(out))
    print(json.dumps(out, indent=1))


def cmd_abstract(a):
    doi = norm_doi(a.doi)
    w = get(f"https://api.openalex.org/works/doi:{doi}")
    if "error" not in w and w.get("abstract_inverted_index"):
        it = oa_item(w, "abstract"); it["abstract"] = inv_to_text(w["abstract_inverted_index"])
        it["topics"] = [t["display_name"] for t in w.get("topics", [])][:5]
    else:
        c = get(f"https://api.crossref.org/works/{urllib.parse.quote(doi)}")
        it = crossref_item(c.get("message", {}), route="abstract")
        it["note"] = "abstract not available" if not it["abstract"] else "abstract from Crossref"
    trace("abstract", vars(a), 1)
    print(json.dumps(it, indent=1))


def cmd_related(a):
    doi = norm_doi(a.doi)
    w = get(f"https://api.openalex.org/works/doi:{doi}?select=id,referenced_works,cited_by_count")
    if "error" in w:
        print(json.dumps(w)); return
    refs = w.get("referenced_works", [])[:50]
    ref_items = []
    if refs:
        ids = "|".join(r.split("/")[-1] for r in refs)
        d = get(f"https://api.openalex.org/works?filter=openalex:{ids}&per_page=50&select=doi,title,publication_date")
        ref_items = [{"doi": norm_doi(x.get("doi")), "title": x.get("title")} for x in d.get("results", [])]
    wid = w["id"].split("/")[-1]
    d = get(f"https://api.openalex.org/works?filter=cites:{wid}&per_page=25&select=doi,title,publication_date")
    cited_by = [{"doi": norm_doi(x.get("doi")), "title": x.get("title")} for x in d.get("results", [])]
    log_dois = {r["doi"] for r in read_log() if r.get("ishika_mark") in ("keep", "more")}
    out = {"references": ref_items, "cited_by": cited_by,
           "overlap_with_kept_papers": [r for r in ref_items + cited_by if r["doi"] in log_dois]}
    trace("related", vars(a), len(ref_items) + len(cited_by))
    print(json.dumps(out, indent=1))


def cmd_fulltext(a):
    """Open-access full text via Europe PMC (rule approved 2026-11-28: fetch full text for
    must-reads whose abstract has no results). Returns the Results section when found."""
    doi = norm_doi(a.doi)
    q = urllib.parse.quote(f'DOI:"{doi}"')
    d = get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={q}&format=json&resultType=lite")
    res = d.get("resultList", {}).get("result", [])
    pmcid = next((r.get("pmcid") for r in res if r.get("pmcid")), None)
    if not pmcid:
        out = {"doi": doi, "available": False, "note": "no open-access full text in Europe PMC yet"}
    else:
        req = urllib.request.Request(
            f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML", headers=UA)
        try:
            xml = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
        except Exception as e:
            xml = ""; out = {"doi": doi, "available": False, "note": str(e)}
        if xml:
            secs = re.findall(r"<sec[^>]*>\s*<title>([^<]*)</title>(.*?)</sec>", xml, re.S)
            pick = [(t, b) for t, b in secs if re.search(r"result|finding", t, re.I)] or secs[:2]
            body = " ".join(clean(b) for _, b in pick)
            out = {"doi": doi, "available": True, "pmcid": pmcid,
                   "sections": [t for t, _ in pick], "text": re.sub(r"\s+", " ", body)[:3000]}
    trace("fulltext", vars(a), 1 if out.get("available") else 0)
    print(json.dumps(out, indent=1))


def read_log():
    if not os.path.exists(LOG):
        return []
    with open(LOG) as f:
        return list(csv.DictReader(f))


def cmd_seen(a):
    doi = norm_doi(a.doi)
    hits = [r for r in read_log() if r["doi"] == doi]
    trace("seen", vars(a), len(hits))
    print(json.dumps({"doi": doi, "seen": bool(hits), "entries": hits}, indent=1))


def cmd_log(a):
    rows = json.load(open(a.file))
    new = not os.path.exists(LOG)
    existing = {(r["doi"], r["week_start"]) for r in read_log()}
    n = 0
    with open(LOG, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new:
            w.writeheader()
        for r in rows:
            if (r.get("doi"), r.get("week_start")) in existing:
                continue
            w.writerow({k: r.get(k, "") for k in LOG_FIELDS}); n += 1
    trace("log", vars(a), n)
    print(json.dumps({"appended": n}))


def main():
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    for name in ("feed", "nber", "search"):
        s = sp.add_parser(name); s.add_argument("--since", required=True); s.add_argument("--until", required=True)
        if name == "feed":
            s.add_argument("--tier", default="all", choices=["core", "broad", "all"])
        if name == "search":
            s.add_argument("--query", required=True); s.add_argument("--n", type=int, default=25)
    for name in ("abstract", "related", "seen", "fulltext"):
        s = sp.add_parser(name); s.add_argument("--doi", required=True)
    s = sp.add_parser("log"); s.add_argument("--file", required=True)
    a = p.parse_args()
    globals()["cmd_" + a.cmd](a)


if __name__ == "__main__":
    main()
