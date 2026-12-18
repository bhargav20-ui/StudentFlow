from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app import storage


class RunFiles(unittest.TestCase):
    def test_parallel_and_reordered_metrics(self):
        with TemporaryDirectory() as folder, patch.object(storage, "RESULTS_DIR", Path(folder)):
            def write(i):
                values = {"latency": i, "tokens": i*2}
                storage.save_run(dict(run_id=f"run-{i}", mode="test",
                                      metrics=dict(reversed(values.items())) if i % 2 else values))
            with ThreadPoolExecutor(6) as pool:
                list(pool.map(write, range(30)))
            with (Path(folder) / "evaluation_results.csv").open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 30)
            self.assertEqual(len(storage.list_runs()), 30)
            for row in rows:
                self.assertEqual(int(row["tokens"]), 2*int(row["latency"]))
            with self.assertRaises(ValueError):
                storage.save_run({"run_id": "../oops"})
