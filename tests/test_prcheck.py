import contextlib
import importlib.machinery
import importlib.util
import io
import os
import tempfile
import unittest
from unittest import mock

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "prcheck")
loader = importlib.machinery.SourceFileLoader("prcheck", PATH)
prcheck = importlib.util.module_from_spec(importlib.util.spec_from_loader("prcheck", loader))
loader.exec_module(prcheck)


def pull(body="x" * 100, login="someone", merged="2026-01-01T00:00:00Z", association="CONTRIBUTOR", kind="User"):
    return {"body": body, "merged_at": merged, "author_association": association, "user": {"login": login, "type": kind}}


def run(argv, answer):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(prcheck, "api", side_effect=answer), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = prcheck.main(argv)
    return code, out.getvalue(), err.getvalue()


class Length(unittest.TestCase):
    def check(self, text, pulls, *options):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "body.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return run(["length", "a/b", path, *options],
                       lambda p, **k: {"login": "Me"} if p == "user" else pulls)

    def test_limit_is_inclusive(self):
        self.assertEqual(self.check("x" * 125, [pull()] * 5)[0], 0)
        self.assertEqual(self.check("x" * 126, [pull()] * 5)[0], 1)

    def test_max_ratio(self):
        self.assertEqual(self.check("x" * 200, [pull()] * 5, "--max-ratio", "2")[0], 0)

    def test_small_sample(self):
        self.assertEqual(self.check("x", [pull()] * 4)[0], 2)

    def test_only_merged_outside_pull_requests_count(self):
        deleted = pull()
        deleted["user"] = None
        skipped = [pull(merged=None), pull(association="MEMBER"), pull(kind="Bot"), pull(login="me"), deleted]
        self.assertEqual(self.check("x", skipped * 5)[0], 2)

    def test_empty_body_and_line_ends(self):
        self.assertEqual(prcheck.body_length(pull(body=None)), 0)
        self.assertEqual(prcheck.body_length(pull(body="a\r\nb\r\n")), 3)


class Search(unittest.TestCase):
    def test_nothing_found(self):
        code, out, _ = run(["search", "a/b", "word"], lambda p, **k: {"total_count": 0, "incomplete_results": False, "items": []})
        self.assertEqual(code, 0)
        self.assertIn("Nothing found", out)

    def test_found(self):
        item = {"number": 7, "title": "Fix it", "state": "closed", "updated_at": "2026-01-02T00:00:00Z",
                "user": None, "pull_request": {"merged_at": "2026-01-02T00:00:00Z"}}
        code, out, _ = run(["search", "a/b", "word"], lambda p, **k: {"total_count": 1, "incomplete_results": True, "items": [item]})
        self.assertEqual(code, 1)
        self.assertIn("merged 2026-01-02  #7  Fix it (ghost)", out)
        self.assertIn("timed out", out)

    def test_quotes_cannot_change_the_query(self):
        queries = []

        def answer(path, **params):
            queries.append(params["q"])
            return {"total_count": 0, "incomplete_results": False, "items": []}
        run(["search", "a/b", 'x" repo:c/d "y'], answer)
        self.assertEqual(queries[0], 'repo:a/b is:pr "x  repo:c/d  y"')


class Errors(unittest.TestCase):
    def test_api_error(self):
        def answer(path, **params):
            raise prcheck.ApiError("no access")
        code, _, err = run(["search", "a/b", "word"], answer)
        self.assertEqual((code, err), (3, "prcheck: no access\n"))

    def test_bad_arguments(self):
        for argv in (["search", "a", "w"], ["search", "a/b/../c", "w"], ["search", "a/b", '""'], ["search", "a/b", "w", "--limit", "0"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                prcheck.main(argv)


if __name__ == "__main__":
    unittest.main()
