# Source Trace

Pin a Markdown claim to an exact passage and catch drift before it ships. Source Trace gives people and coding agents a reproducible path from a sentence to UTF-8 source lines, with a SHA-256 fingerprint for each source snapshot.

- Find an anchored claim whose wording changed without an evidence review.
- Catch missing sources, moved line ranges, changed source bytes, and edited quotations.
- Get a draft line and claim ID for each failure. Use `--json` in CI or an agent workflow.

## Try it

Run from this repository using Python 3.10 or later.

```bash
python skills/source-trace/scripts/source_trace.py verify examples/draft.md examples/ledger.json
```

```text
1 anchored claim(s), 0 finding(s).
```

Run the same ledger against the [edited draft](examples/draft-edited.md).

```bash
python skills/source-trace/scripts/source_trace.py verify examples/draft-edited.md examples/ledger.json
```

```text
examples/draft-edited.md:3 claim-changed [pilot-total]: Claim wording differs from the ledger.
1 anchored claim(s), 1 finding(s).
```

File separators in text reports follow the host operating system.

## Use it on your draft

1. End a claim line with a stable ID, like `The pilot shipped 18 units. <!-- claim:pilot-total -->`.
2. Freeze a source as plain UTF-8 text inside the future ledger's directory. Record its inclusive line range, with the first line numbered 1.
3. Preview the ledger. Save the approved output as `ledger.json`.

```bash
python skills/source-trace/scripts/source_trace.py capture examples/draft.md examples/ledger.json pilot-total --source evidence/pilot-log.txt 2 3
```

Run `capture` again on the saved ledger for another claim. Each invocation preserves other entries and replaces the specified claim's evidence list in the proposal. Repeat `--source PATH START END` to include multiple sources for one claim. Use the [example ledger](examples/ledger.json) as a format reference.

`verify` compares the claim line's trimmed Markdown prefix to the ledger's `claim` value. It compares the full snapshot byte hash and then compares the selected text, with CRLF and CR normalized to LF for the excerpt. A changed snapshot outside the excerpt still raises a hash finding. Keep the exact byte version of the source with your review materials.

## Agent Skill

Add the [skill folder](skills/source-trace/SKILL.md) to your agent's skills directory. In a folder that contains a tagged draft and its ledger, ask the agent to use `source-trace` and list every failed claim with its source location.

## Scope

The CLI checks explicitly tagged, single-line claims and local UTF-8 sources under the ledger directory. It skips fenced code and lines indented by four spaces or a tab. Review whether a source really supports a claim and whether untagged claims need evidence. The verifier has no network calls and does not authenticate source provenance.

Verify exits with `0` for no findings, `1` for findings, and `2` for unreadable or malformed inputs. Capture writes a proposed ledger to standard output.

Run the tests with `python -m unittest discover -s tests`.

## Related checks

- [Figure Crosscheck](https://github.com/jsksjosk199-lang/figure-crosscheck) — Check marked counts and percentages against exact CSV rows.
