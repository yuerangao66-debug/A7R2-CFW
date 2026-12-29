"""Opt-in check using a separately supplied Windows installer, read only."""
from pathlib import Path
import json
import os
import tempfile
import unittest
import p0

HERE = Path(__file__).resolve().parents[1]
SAMPLE = Path(os.environ.get("A7R2_SAMPLE") or HERE / "samples" / p0.EXE)


class LocalInstaller(unittest.TestCase):
    def setUp(self):
        if not SAMPLE.is_file():
            raise FileNotFoundError("Set A7R2_SAMPLE to the local ILCE-7RM2 4.01 installer")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.xml"

    def test_installer_and_negative_controls(self):
        base = json.loads((HERE / "baseline.json").read_text(encoding="utf-8"))
        self.assertEqual(p0.inventory(SAMPLE), base)
        self.assertEqual(base["entry_count"], 28)
        self.assertEqual(base["updater_xml_count"], 14)
        with SAMPLE.open("rb") as fp:
            rows = p0.read_catalog(fp)
            for row in rows:
                n = row["bytes"]
                if row["name"].endswith(".xml"):
                    self.path.write_bytes(p0.read_exact(fp, n))
                    outcome = p0.labels(self.path)
                    self.assertTrue(outcome["updater_marker"])
                    self.assertFalse(outcome["candidate_only"])
                    self.assertEqual(outcome["matches"], [])
                else:
                    fp.seek(n, 1)


if __name__ == "__main__":
    unittest.main()
