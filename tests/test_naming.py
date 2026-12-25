"""Only synthetic data. No source tables, models or network access."""
import csv
import gzip
import io
from pathlib import Path
import subprocess
import tempfile
import unittest

from tools.check_naming import FROZEN, file_issues, git_issues
from tools.research_naming import UNCLASSIFIED, reference_status_for_output

OLD = "No_Inc"  # naming: fixture
UPPER = "NO_Inc"  # naming: fixture
UNDERSCORE = "Inc_Unclassified"  # naming: fixture


class TestReferenceOutput(unittest.TestCase):
    def test_reference_only(self):
        self.assertEqual(reference_status_for_output(OLD), "Inc Unclassified")
        self.assertEqual(reference_status_for_output(UNCLASSIFIED), UNCLASSIFIED)
        for raw in (None, "", "NA", "unknown", "conflict", "labels", "skipped",
                    "failed", "incomplete", "unscoreable", "Inc_other"):
            with self.subTest(raw=raw):
                self.assertEqual(reference_status_for_output(raw), raw)

    def test_uppercase_needs_source_confirmation(self):
        with self.assertRaises(ValueError):
            reference_status_for_output(UPPER)
        self.assertEqual(reference_status_for_output(UPPER, uppercase_verified=True), UNCLASSIFIED)

    def test_ambiguous_input_never_becomes_empty(self):
        for raw in (OLD + ";Inc18", "Inc18;" + UPPER, OLD + " ", UNDERSCORE):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                reference_status_for_output(raw, uppercase_verified=True)

    def test_preserves_source_prediction_order_and_counts(self):
        source = f"id,ref_status,result,n\n1,{OLD},Inc18,1\n2,labels,{UNCLASSIFIED},0\n"
        original = list(csv.DictReader(io.StringIO(source)))
        exported = [dict(row, ref_status=reference_status_for_output(row["ref_status"]))
                    for row in original]
        self.assertEqual(original[0]["ref_status"], OLD)
        self.assertEqual(list(exported[0]), ["id", "ref_status", "result", "n"])
        self.assertEqual([list(row.values()) for row in exported],
                         [["1", UNCLASSIFIED, "Inc18", "1"], ["2", "labels", UNCLASSIFIED, "0"]])


class TestNamingCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.write("notes.md", f"baseline\n{OLD}\n")
        for path in FROZEN:
            self.write(path, OLD)
        self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root)

    def commit(self):
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgSign=false", "commit", "-qm", "fixture")

    def write(self, path, content):
        target = self.root / path
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text(content, encoding="utf-8", newline="\n")
        self.git("add", "--", path)

    def test_unchanged_history_and_deleted_lines(self):
        self.write("notes.md", f"updated\n{OLD}\n{UNCLASSIFIED}\n")
        self.assertEqual(list(git_issues(self.root)), [])
        self.write("notes.md", f"updated\n{UNCLASSIFIED}\n")
        self.assertEqual(list(git_issues(self.root)), [])

    def test_frozen_edits_deletions_and_renames(self):
        self.assertEqual(len(FROZEN), 4)
        a, b, c, _ = sorted(FROZEN)
        self.write(a, UNCLASSIFIED)
        self.git("rm", "-q", b)
        self.git("mv", c, "moved.csv")
        found = list(git_issues(self.root))
        for name in (a, b, c):
            self.assertTrue(any(line.startswith(name + ":") for line in found))

    def test_new_and_changed_lines(self):
        self.write("表 格.csv", f"name\n{UPPER}\n{UNDERSCORE}\n")
        self.write("notes.md", f"baseline\n{OLD}\n+++ {OLD}\n")
        issues = list(git_issues(self.root))
        self.assertEqual(len(issues), 3)
        for location in ("表 格.csv:2:", "表 格.csv:3:", "notes.md:3:"):
            self.assertTrue(any(line.startswith(location) for line in issues))

    def test_exceptions_are_local(self):
        self.write("quote.md", f"{OLD} <!-- naming: history -->\n{OLD}\n")
        self.write("out.csv", f"{UPPER} <!-- naming: history -->\n")
        self.write("out.py", f"value = '{OLD}'  # naming: legacy-input\n")
        issues = list(git_issues(self.root))
        self.assertEqual(len(issues), 3)
        self.assertTrue(any("quote.md:2:" in issue for issue in issues))

    def test_full_range_and_staging(self):
        self.write("new.md", OLD)
        self.commit()
        self.write("other.md", UNCLASSIFIED)
        self.commit()
        self.assertEqual(list(git_issues(self.root)), [])
        self.assertEqual(len(list(git_issues(self.root, "HEAD~2"))), 1)
        self.assertEqual(list(git_issues(self.root, "HEAD~1")), [])

    def test_local_gzip_is_read_only(self):
        path = self.root / "private.csv.gz"
        with gzip.open(path, "wt", encoding="utf-8-sig") as stream:
            stream.write(f"ref_status\n{UNCLASSIFIED}\n{OLD}\n")
        before = path.read_bytes()
        issues = list(file_issues(path))
        self.assertEqual(len(issues), 1)
        self.assertIn(":3:", issues[0])
        self.assertEqual(path.read_bytes(), before)

    def test_staged_gzip_checks_blob_not_worktree(self):
        path = self.root / "example.csv.gz"
        path.write_bytes(gzip.compress(f"ref_status\n{UPPER}\n".encode()))
        self.git("add", "--", path.name)
        path.write_bytes(gzip.compress(f"ref_status\n{UNCLASSIFIED}\n".encode()))
        self.assertEqual(list(file_issues(path)), [])
        self.assertEqual(len(list(git_issues(self.root))), 1)
        self.commit()
        self.assertEqual(len(list(git_issues(self.root, "HEAD~1"))), 1)

    def test_original_identifiers_are_not_status_codes(self):
        path = self.root / "table.csv"
        path.write_text(f'record_id,header,ref_status\n{OLD},"a, {UPPER}",labels\n'
                        f'id2,b,{OLD}\n', encoding="utf-8-sig")
        issues = list(file_issues(path))
        self.assertEqual(len(issues), 1)
        self.assertIn(":3:", issues[0])

    def test_malformed_table_fails_closed(self):
        path = self.root / "table.tsv"
        path.write_text("id\tref_status\n1\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            list(file_issues(path))


if __name__ == "__main__":
    unittest.main()
