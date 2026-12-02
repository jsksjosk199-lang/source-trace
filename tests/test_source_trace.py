import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/source-trace/scripts/source_trace.py"


class SourceTraceTests(unittest.TestCase):
    def cli(self, *args, status):
        result = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                                cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, status, result.stderr or result.stdout)
        return result

    def test_valid_example_and_wording_drift(self):
        self.cli("verify", "examples/draft.md", "examples/ledger.json", status=0)
        result = self.cli("verify", "examples/draft-edited.md", "examples/ledger.json", "--json", status=1)
        findings = json.loads(result.stdout)["findings"]
        self.assertEqual([(item["line"], item["code"]) for item in findings], [(3, "claim-changed")])

    def test_capture_multiple_sources_and_detect_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            draft = root / "draft.md"
            ledger = root / "ledger.json"
            draft.write_bytes(b"18 units. <!-- claim:units -->\n")
            (root / "pack.txt").write_bytes(b"Header\r\n18 units packed\r\n")
            ship = root / "ship.txt"
            ship.write_bytes(b"18 units shipped\n")
            result = self.cli("capture", draft, ledger, "units", "--source", "pack.txt", 2, 2,
                              "--source", "ship.txt", 1, 1, status=0)
            self.assertFalse(ledger.exists())
            ledger.write_text(result.stdout, encoding="utf-8")
            self.cli("verify", draft, ledger, status=0)
            ship.write_bytes(b"19 units shipped\n")
            result = self.cli("verify", draft, ledger, "--json", status=1)
            codes = {item["code"] for item in json.loads(result.stdout)["findings"]}
            self.assertEqual(codes, {"snapshot-changed", "quote-mismatch"})

    def test_duplicated_and_unused_anchors(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / "draft.md"
            draft.write_bytes(b"```html\nA <!-- claim:inside -->\n```\n"
                              b"A <!-- claim:one -->\nB <!-- claim:one -->\n"
                              b"C <!-- claim:one --> tail\n")
            result = self.cli("verify", draft, "examples/ledger.json", "--json", status=1)
            report = json.loads(result.stdout)
            self.assertEqual(report["counts"]["anchored_claims"], 1)
            self.assertEqual({item["code"] for item in report["findings"]},
                             {"duplicate-anchor", "invalid-anchor", "missing-entry", "unused-entry"})

    def test_reject_path_outside_ledger(self):
        result = self.cli("capture", "examples/draft.md", "examples/ledger.json", "pilot-total",
                          "--source", "../README.md", 1, 1, status=2)
        self.assertIn("relative to the ledger", result.stderr)


if __name__ == "__main__":
    unittest.main()
