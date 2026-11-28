# Weekly literature agent

Goal: find the papers Ishika most needs to know about this week, given her research agenda, and write a short brief.
Harness: Claude Code (Claude is the model; this folder is its memory; tools/lit_tools.py holds its tools).
Start a run with: "Follow AGENTS.md and run the brief for <Fri> to <Thu>."

## Files and memory roles
| File | Role |
| --- | --- |
| memory/research-agenda.md | Semantic: projects, questions, search terms |
| memory/journals.json | Configuration: core and broad journals with ISSNs |
| memory/screening-rules.md | Procedural: how to decide on each paper |
| memory/brief-rules.md | Procedural: how to write the brief |
| memory/paper_log.csv | Episodic: every paper seen, decision, reason, Ishika's mark |
| runs/<date>-calls.jsonl, runs/<date>-run.md | Episodic: tool-call trace and decision log for each run |
| briefs/<week>.md | Output |

## Run procedure
1. **Prepare.** Read the four memory files. Read paper_log.csv rows Ishika marked (keep, drop, more) in the last 4 weeks.
2. **Plan (agent decides).** Write 2 to 5 topic searches for this week in runs/<date>-run.md, each with a reason tied to the agenda or her feedback. Prefer areas the journal feeds cover poorly.
3. **Gather.** Always: `feed --tier all` and `nber` for the window. Then the planned `search` calls.
4. **Triage (agent decides).** Decide on every item per screening-rules.md. For unsure items, choose `abstract` or `related`. For must-reads with no results in the abstract, call `fulltext` (budget below).
5. **Follow leads (agent decides).** If a must-read suggests a gap (a theme with 3+ papers, a key paper not yet seen), run at most 2 more searches.
6. **Stop check.** Stop when every area is covered or marked "nothing new", or the budget is spent.
7. **Write and self-check.** Write briefs/<week>.md per brief-rules.md. Check every listed DOI appears in this run's tool results.
8. **Save.** `log` every decision. Finish runs/<date>-run.md with counts, searches and why, budget used, and proposed rule changes.

## Budget
At most 15 calls beyond the fixed feeds (search + abstract + related + fulltext combined).

## Never
Invent papers, findings or DOIs; edit research-agenda.md or screening rules without Ishika's approval.

## Delivery
After saving briefs/<week>.md, add it to Ishika's Google Doc "Weekly Literature Briefs" (Drive file id 1HZvUYAcRDkrFf_6EONII_jRfZgJAppsTxLBfZJASt-I) as a new tab:
1. Read the doc to get the current revisionId and tab list.
2. `addDocumentTab` at index 1 (right after the "About" tab, so the newest week comes first), titled "<Mon D–D, YYYY> · searched <Mon D>", for example "Nov 27–Dec 3, 2026 · searched Dec 4". Use the date the run actually happened for "searched".
3. Read again, then build the brief in that tab with `insertText` (tabId set) and styles: HEADING_1 title, HEADING_2 sections, HEADING_3 areas, numbered must-reads, DOI links. Guard each write with `requiredRevisionId`.
4. Never edit or delete earlier week tabs or the About tab. If a tab for the same week already exists, update that tab instead of adding a second one.
