import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tjnj.cli import main
from tjnj.download.registry import Region


class FakeDownloader:
    def __init__(self, year, output, args):
        self.year = year
        self.output = output

    def run(self):
        (self.output / str(self.year) / "raw").mkdir(parents=True)
        return {"year": self.year, "status": "ENTRY_UNAVAILABLE" if self.year == 2026 else "LINKED_CRAWL_OK"}


class TestCLI(unittest.TestCase):
    def test_data_layout_and_partial_exit(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(
            "tjnj.cli.REGIONS", {"shanghai": Region("上海", (2026, 2025), FakeDownloader)}
        ):
            self.assertEqual(main(["download", "--data-dir", d]), 2)
            root = Path(d) / "shanghai"
            self.assertTrue((root / "2025/raw").is_dir())
            results = json.loads((root / "summary.json").read_text())
            self.assertEqual([r["year"] for r in results], [2026, 2025])

    def test_unsupported_region(self):
        with self.assertRaises(SystemExit) as error:
            main(["download", "--region", "jiangxi"])
        self.assertEqual(error.exception.code, 2)
