# Weekly literature agent

An AI agent that reads new papers in health policy and adjacent fields every Friday and writes a short brief, organized around my research agenda. Built in Nov 2026 for a GenAI for Health course, and kept as a working tool.

- **How it runs:** Claude Code is the harness and Claude is the model. `AGENTS.md` is the run procedure, `memory/` holds what the agent knows, `tools/lit_tools.py` holds what it can do.
- **Sources:** new articles from 21 journals (Crossref), NBER working papers (Crossref), topic searches (OpenAlex), open-access full text (Europe PMC). No API keys needed.
- **Outputs:** `briefs/` (weekly brief), `runs/` (decision log and tool-call trace), `memory/paper_log.csv` (every paper seen and my keep or drop mark).

## Run it
Open this folder in Claude Code and say: "Follow AGENTS.md and run the brief for <Fri> to <Thu>."

## Teach it
Mark papers in `memory/paper_log.csv` (`ishika_mark`: keep, drop or more). The next run reads the marks and proposes rule changes, which I approve before they go into `memory/screening-rules.md`.

## Network hosts it needs
api.crossref.org, api.openalex.org, www.ebi.ac.uk
