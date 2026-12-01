import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from onchain_agent.import_raw import import_raw
from onchain_agent.raw_data import POOL, DataError


def empty_day(directory, day, block, complete=True):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"events_{day}.ndjson").write_bytes(b"")
    (directory / f"fetch_status_{day}.json").write_text(json.dumps({"pool": POOL, "date_utc": day,
        "complete": complete, "first_block": block, "last_block": block, "last_completed_block": block,
        "logs": 0, "bytes": 0}))


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source, self.destination = self.root / "incoming", self.root / "data"
        empty_day(self.source, "2026-09-01", 1)

    def test_copy_is_validated_idempotent_and_preserves_source(self):
        result = import_raw([self.source], self.destination)
        self.assertEqual(len(result["created_files"]), 2)
        self.assertEqual(result["data_quality"]["coverage"]["status"], "complete")
        self.assertEqual(len(import_raw([self.source], self.destination)["created_files"]), 0)
        self.assertTrue((self.source / "events_2026-09-01.ndjson").exists())

    def test_conflicting_input_never_overwrites_existing_evidence(self):
        import_raw([self.source], self.destination)
        path = self.destination / "raw/fetch_status_2026-09-01.json"
        previous = path.read_bytes()
        empty_day(self.source, "2026-09-01", 2)
        with self.assertRaisesRegex(DataError, "Conflicting"):
            import_raw([self.source], self.destination)
        self.assertEqual(path.read_bytes(), previous)

    def test_invalid_or_discontinuous_dataset_is_not_published(self):
        for day, block, complete in [("2026-09-02", 3, True), ("2026-09-02", 2, False)]:
            empty_day(self.source, day, block, complete)
            with self.assertRaisesRegex(DataError, "failed validation"):
                import_raw([self.source], self.destination)
            self.assertEqual(list((self.destination / "raw").iterdir()), [])

    def test_interrupted_publish_rolls_back_only_new_files(self):
        link = os.link
        calls = []
        def interrupted(a, b):
            calls.append(b)
            if len(calls) == 2:
                raise OSError("simulated filesystem error")
            return link(a, b)
        with patch("onchain_agent.import_raw.os.link", side_effect=interrupted), self.assertRaises(OSError):
            import_raw([self.source], self.destination)
        self.assertEqual(list((self.destination / "raw").iterdir()), [])
