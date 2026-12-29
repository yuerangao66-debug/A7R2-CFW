"""Synthetic labels exercise the scanner only."""
from pathlib import Path
import tempfile
import unittest
import p0

class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.xml"

    def test_all_label_pairs(self):
        for words in p0.TERMS.values():
            for encoding in p0.ENCODINGS:
                with self.subTest(words=words, encoding=encoding):
                    data = ('<test>' + ' | '.join(words) + '</test>').encode(encoding)
                    self.path.write_bytes(data)
                    result = p0.labels(self.path)
                    self.assertTrue(result["candidate_only"])
                    self.assertEqual(result["runtime_binding"], "unknown")
                    self.assertEqual(data, self.path.read_bytes())

    def test_single_word(self):
        self.path.write_bytes(b"<test>Focus Standard</test>")
        self.assertFalse(p0.labels(self.path)["candidate_only"])

    def test_updater_exclusion(self):
        self.path.write_bytes(b"<FIRMUP_RESOURCE>Focus Standard | Focus Settings</FIRMUP_RESOURCE>")
        self.assertFalse(p0.labels(self.path)["candidate_only"])

    def test_wrong_size(self):
        self.path.write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError, "Size mismatch"):
            p0.inventory(self.path)

    def test_wrong_digest(self):
        from unittest.mock import patch

        self.path.write_bytes(b"local test string")
        with patch.object(p0, "SIZE", self.path.stat().st_size):
            with self.assertRaisesRegex(ValueError, "Different sample"):
                p0.inventory(self.path)


if __name__ == "__main__":
    unittest.main()
