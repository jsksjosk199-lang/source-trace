---
name: source-trace
description: Verify the wording, line spans, exact excerpts, and snapshot hashes behind explicitly tagged claims in a Markdown draft. Use when a report, fact sheet, or announcement must preserve a reproducible trail to local source files before handoff.
---

# Source Trace

Use Python 3.10 or newer to run the [CLI](scripts/source_trace.py) and audit a draft against its evidence ledger. A claim has a stable identifier such as `<!-- claim:pilot-total -->` at the end of its line. The JSON ledger contains `version: 1` and a `claims` object keyed by these identifiers. Each entry carries `claim` text and one or more `evidence` records.

```bash
python scripts/source_trace.py verify path/to/draft.md path/to/ledger.json --json
```

Resolve the script under this skill directory. Interpret evidence paths relative to the ledger. The report flags missing or unused entries, changed claim wording, invalid source locations, revised snapshots, and quotation differences. Exit `1` means findings exist. Exit `2` indicates an input error. Report the affected claim, draft line, and evidence location when available.

With the author's authorization, prepare or refresh an entry from the exact snapshot and reviewed line range. `capture` outputs a complete proposed ledger for review. Add another `--source PATH START END` for each supporting excerpt on that claim. Existing evidence for the same claim is replaced in the proposal, so include the full set.

```bash
python scripts/source_trace.py capture draft.md ledger.json pilot-total --source evidence/pilot.txt 2 3
```

Verify the source actually supports the claim in context when asked to assess it. The hash and quote checks establish local consistency. Mark interpretive, untagged, or unavailable evidence separately. Make no claim about the external origin of a local snapshot without independent evidence.
