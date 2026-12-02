#!/usr/bin/env python3
"""Verify Markdown claim anchors against pinned local evidence."""

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath


CLAIM_ID = r"[a-z0-9]+(?:-[a-z0-9]+)*"
MARKER = re.compile(r"<!--\s*claim:([^<>]*?)\s*-->")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
SHA256 = re.compile(r"[a-f0-9]{64}")


class InputError(ValueError):
    """The inputs cannot be interpreted."""


@dataclass(frozen=True)
class Finding:
    code: str
    claim: str | None
    line: int | None
    message: str


def load_claims(text: str) -> tuple[dict[str, tuple[int, str]], list[Finding]]:
    claims = {}
    findings = []
    fence = ""
    for line_number, line in enumerate(text.splitlines(), 1):
        block = FENCE.match(line)
        if fence:
            if block and block[1].startswith(fence) and not block[2].strip():
                fence = ""
            continue
        if block:
            fence = block[1]
            continue
        if line.startswith(("    ", "\t")):
            continue
        markers = list(MARKER.finditer(line))
        if not markers:
            continue
        marker = markers[0]
        claim_id = marker[1]
        claim_text = line[:marker.start()].strip()
        if (len(markers) != 1 or not re.fullmatch(CLAIM_ID, claim_id)
                or not claim_text or line[marker.end():].strip()):
            findings.append(Finding("invalid-anchor", None, line_number,
                                    "End a nonempty claim line with one valid claim marker."))
        elif claim_id in claims:
            findings.append(Finding("duplicate-anchor", claim_id, line_number,
                                    f"Claim ID first used on line {claims[claim_id][0]}."))
        else:
            claims[claim_id] = (line_number, claim_text)
    return claims, findings


def unique_pairs(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def load_ledger(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_pairs)
    if (not isinstance(data, dict) or type(data.get("version")) is not int
            or data["version"] != 1 or not isinstance(data.get("claims"), dict)):
        raise InputError("The ledger must contain version 1 and a claims object.")
    for claim_id, entry in data["claims"].items():
        if not re.fullmatch(CLAIM_ID, claim_id) or not isinstance(entry, dict):
            raise InputError(f"Invalid ledger entry for claim {claim_id!r}.")
        if not isinstance(entry.get("claim"), str) or not entry["claim"].strip():
            raise InputError(f"Ledger claim {claim_id!r} must have nonempty claim text.")
        if not isinstance(entry.get("evidence"), list):
            raise InputError(f"Ledger claim {claim_id!r} must have an evidence array.")
    return data["claims"]


def snapshot(root: Path, relative: str) -> tuple[list[str], str]:
    posix_path = PurePosixPath(relative)
    if (posix_path.is_absolute() or PureWindowsPath(relative).drive
            or not posix_path.parts or ".." in posix_path.parts or "\\" in relative):
        raise InputError("Evidence paths must be sibling or descendant POSIX paths relative to the ledger.")
    path = (root / posix_path).resolve()
    if not path.is_relative_to(root):
        raise InputError("Evidence resolves outside the ledger directory.")
    if not path.is_file():
        raise InputError("Evidence is missing or is not a regular file.")
    raw = path.read_bytes()
    lines = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines, hashlib.sha256(raw).hexdigest()


def read_span(lines: list[str], start: int, end: int) -> str:
    if not (1 <= start <= end <= len(lines)):
        raise InputError(f"Evidence span {start}-{end} is outside the available range of {len(lines)} lines.")
    excerpt = "\n".join(lines[start - 1:end])
    if not excerpt.strip():
        raise InputError("Evidence span must include nonwhitespace text.")
    return excerpt


def evidence_findings(root: Path, claim_id: str, claim_line: int, evidence: list) -> list[Finding]:
    if not evidence:
        return [Finding("missing-evidence", claim_id, claim_line, "Add at least one evidence record.")]
    findings = []
    for index, item in enumerate(evidence, 1):
        if (not isinstance(item, dict) or not isinstance(item.get("path"), str)
                or not isinstance(item.get("sha256"), str) or not SHA256.fullmatch(item["sha256"])
                or type(item.get("start")) is not int or type(item.get("end")) is not int
                or not isinstance(item.get("quote"), str) or not item["quote"].strip()):
            findings.append(Finding("invalid-evidence", claim_id, claim_line,
                                    f"Evidence {index} needs a path, start, end, quote and lowercase SHA-256."))
            continue
        location = f"{item['path']}:{item['start']}-{item['end']}"
        try:
            lines, digest = snapshot(root, item["path"])
        except (OSError, ValueError, RuntimeError) as error:
            findings.append(Finding("unreadable-evidence", claim_id, claim_line, f"{location}: {error}"))
            continue
        if digest != item["sha256"]:
            findings.append(Finding("snapshot-changed", claim_id, claim_line, f"{location}: SHA-256 changed."))
        try:
            excerpt = read_span(lines, item["start"], item["end"])
        except InputError as error:
            findings.append(Finding("invalid-span", claim_id, claim_line, f"{location}: {error}"))
            continue
        if excerpt != item["quote"]:
            findings.append(Finding("quote-mismatch", claim_id, claim_line,
                                    f"{location}: excerpt differs from the ledger quote."))
    return findings


def verify(draft: Path, ledger: Path) -> dict:
    claims, findings = load_claims(draft.read_text(encoding="utf-8-sig"))
    entries = load_ledger(ledger)
    if not claims:
        findings.append(Finding("no-claims", None, None, "Add a claim anchor before running verification."))
    for claim_id, (line, text) in claims.items():
        if claim_id not in entries:
            findings.append(Finding("missing-entry", claim_id, line, "Claim has no ledger entry."))
            continue
        entry = entries[claim_id]
        if text != entry["claim"]:
            findings.append(Finding("claim-changed", claim_id, line, "Claim wording differs from the ledger."))
        findings.extend(evidence_findings(ledger.parent.resolve(), claim_id, line, entry["evidence"]))
    for claim_id in sorted(entries.keys() - claims.keys()):
        findings.append(Finding("unused-entry", claim_id, None, "Ledger entry has no claim anchor in the draft."))
    return {
        "version": 1,
        "counts": {"anchored_claims": len(claims), "ledger_entries": len(entries), "findings": len(findings)},
        "findings": [asdict(finding) for finding in findings],
    }


def capture(draft: Path, ledger: Path, claim_id: str, sources: list[list[str]]) -> dict:
    claims, findings = load_claims(draft.read_text(encoding="utf-8-sig"))
    if findings:
        raise InputError(f"Draft anchor on line {findings[0].line}: {findings[0].message}")
    if claim_id not in claims:
        raise InputError(f"Claim ID {claim_id!r} is missing from the draft.")
    entries = load_ledger(ledger) if ledger.exists() else {}
    root = ledger.parent.resolve()
    evidence = []
    for path, raw_start, raw_end in sources:
        start, end = int(raw_start), int(raw_end)
        lines, digest = snapshot(root, path)
        evidence.append({"path": path, "start": start, "end": end,
                         "quote": read_span(lines, start, end), "sha256": digest})
    entries[claim_id] = {"claim": claims[claim_id][1], "evidence": evidence}
    return {"version": 1, "claims": entries}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify_parser = commands.add_parser("verify", help="Check anchors and pinned evidence")
    verify_parser.add_argument("draft", type=Path)
    verify_parser.add_argument("ledger", type=Path)
    verify_parser.add_argument("--json", action="store_true")
    capture_parser = commands.add_parser("capture", help="Preview a ledger with one claim entry replaced")
    capture_parser.add_argument("draft", type=Path)
    capture_parser.add_argument("ledger", type=Path)
    capture_parser.add_argument("claim_id")
    capture_parser.add_argument("--source", nargs=3, metavar=("PATH", "START", "END"),
                                required=True, action="append")
    args = parser.parse_args(argv)
    try:
        if args.command == "capture":
            updated = capture(args.draft, args.ledger, args.claim_id, args.source)
            print(json.dumps(updated, indent=2, ensure_ascii=True))
            return 0
        report = verify(args.draft, args.ledger)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"source-trace: {error}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=True))
    else:
        for finding in report["findings"]:
            line = f":{finding['line']}" if finding["line"] else ""
            claim = f" [{finding['claim']}]" if finding["claim"] else ""
            print(f"{args.draft}{line} {finding['code']}{claim}: {finding['message']}")
        count = report["counts"]
        print(f"{count['anchored_claims']} anchored claim(s), {count['findings']} finding(s).")
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
