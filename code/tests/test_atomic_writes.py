"""Tests that mergeable per-repo outputs are written atomically (bead agent-impact-h02).

Run from code/:  uv run python tests/test_atomic_writes.py
"""
import csv
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from find_tools import write_file_list
from utils import import_export


@dataclass
class Row:
    name: str
    when: str


def test_write_dataclasses_atomic():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "out.csv"
        import_export.write_dataclasses_to_csv(p, [Row("a", "2026-01-01")], Row)
        assert not Path(str(p) + ".tmp").exists()
        rows = import_export.read_dataclasses_from_csv(p, Row)
        assert rows == [Row("a", "2026-01-01")]

        # a failure mid-write must leave the previous file intact, no tmp left
        original = p.read_text()
        orig_writerow = csv.DictWriter.writerow

        def boom(self, row):
            raise IOError("simulated disk full")

        csv.DictWriter.writerow = boom
        try:
            import_export.write_dataclasses_to_csv(
                p, [Row("b", "2026-02-02"), Row("c", "2026-03-03")], Row
            )
            raise AssertionError("should have raised")
        except IOError:
            pass
        finally:
            csv.DictWriter.writerow = orig_writerow
        assert p.read_text() == original
        assert not Path(str(p) + ".tmp").exists()
    print("ok: write_dataclasses_to_csv atomic")


def test_write_file_list_atomic():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "files.txt"
        write_file_list(p, ["a/b.py", "c.md"])
        assert p.read_text() == "a/b.py\nc.md"
        assert not Path(str(p) + ".tmp").exists()

        original = p.read_text()
        orig_open = open

        class Boom(Exception):
            pass

        # simulate failure during write: patch os.replace to raise
        import os
        orig_replace = os.replace

        def boom_replace(src, dst):
            raise Boom("simulated crash")

        os.replace = boom_replace
        try:
            write_file_list(p, ["x"])
            raise AssertionError("should have raised")
        except (Boom, RuntimeError):
            pass
        finally:
            os.replace = orig_replace
        assert p.read_text() == original  # old file intact
        assert not Path(str(p) + ".tmp").exists()  # tmp cleaned up
    print("ok: write_file_list atomic")


if __name__ == "__main__":
    test_write_dataclasses_atomic()
    test_write_file_list_atomic()
    print("all atomic-write tests passed")
