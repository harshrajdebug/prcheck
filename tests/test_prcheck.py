import base64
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


class Project:
    """A small fake GitHub. Files maps "owner/repo/path" to the text of the file."""

    def __init__(self, files, pulls=(), commits=()):
        self.files, self.pulls, self.commits = files, list(pulls), list(commits)

    def __call__(self, path, **params):
        if path == "user":
            return {"login": "Me"}
        if path == "search/issues":
            return {"total_count": 0, "incomplete_results": False, "items": []}
        parts = path.split("/")
        repo, rest = "/".join(parts[1:3]), parts[3:]
        if not rest:
            return {}
        if rest[0] == "pulls":
            return self.pulls
        if rest[0] == "commits":
            return self.commits
        wanted = "/".join([repo] + [p for p in rest[1:] if p])
        if wanted in self.files:
            return {"content": base64.b64encode(self.files[wanted].encode()).decode()}
        entries = {}
        for name in self.files:
            if name.startswith(wanted + "/"):
                first, _, more = name[len(wanted) + 1:].partition("/")
                full = name[len(repo) + 1:len(name) - len(more) - (1 if more else 0)]
                entries[first] = {"name": first, "path": full, "type": "dir" if more else "file", "html_url": f"url:{repo}/{full}"}
        if not entries:
            raise prcheck.NotFound("not found")
        return list(entries.values())


def commit(message, parents=1):
    return {"commit": {"message": message}, "parents": [{}] * parents}


class Rules(unittest.TestCase):
    def test_files_and_lines(self):
        project = Project({"a/b/CONTRIBUTING.md": "Hello\nSign off your commits, see DCO.\nOpen an issue before a pull request.",
                           "a/b/.github/AI_POLICY.md": "Tell us if you used an LLM.\x1b[2J",
                           "a/.github/SECURITY.md": "Mail us", "a/.github/CONTRIBUTING.md": "LLM of the owner"},
                          commits=[commit("x\n\nSigned-off-by: A <a@b.c>"), commit("y"), commit("Merge", 2)])
        code, out, _ = run(["rules", "a/b"], project)
        self.assertEqual(code, 0)
        self.assertIn("Security policy: url:a/.github/SECURITY.md", out)
        self.assertIn("Contributing guide: url:a/b/CONTRIBUTING.md", out)
        self.assertIn("CONTRIBUTING.md:2: Sign off", out)
        self.assertIn("CONTRIBUTING.md:3: Open an issue", out)
        self.assertIn(".github/AI_POLICY.md:1: Tell us", out)
        self.assertIn("Changelog: not mentioned", out)
        self.assertIn("Signed-off commits: 1 of the last 2", out)
        self.assertNotIn("LLM of the owner", out)
        self.assertNotIn("\x1b", out)

    def test_words_that_only_look_like_ai(self):
        code, out, _ = run(["rules", "a/b"], Project({"a/b/CONTRIBUTING.md": "Wait for the email, said Main."}))
        self.assertIn("AI tools: not mentioned", out)

    def test_line_limit(self):
        code, out, _ = run(["rules", "a/b", "--lines", "2"], Project({"a/b/CONTRIBUTING.md": "DCO\n" * 5}))
        self.assertIn("and 3 more lines", out)


class Stats(unittest.TestCase):
    def dated(self, merged):
        return dict(pull(merged=merged), created_at="2026-01-01T00:00:00Z", closed_at="2026-01-09T00:00:00Z")

    def test_rate_and_days(self):
        pulls = [self.dated("2026-01-03T00:00:00Z")] * 3 + [self.dated(None)] * 3
        code, out, _ = run(["stats", "a/b"], Project({}, pulls))
        self.assertEqual(code, 0)
        self.assertIn("3 of 6 were merged (50%)", out)
        self.assertIn("less than 2.0 days", out)

    def test_nothing_merged(self):
        code, out, _ = run(["stats", "a/b"], Project({}, [self.dated(None)] * 5))
        self.assertEqual((code, out), (0, "Outside pull requests: 0 of 5 were merged (0%)\n"))

    def test_small_sample(self):
        self.assertEqual(run(["stats", "a/b"], Project({}))[0], 2)


class Template(unittest.TestCase):
    def check(self, text, files):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "body.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return run(["template", "a/b", path], Project(files))

    def test_missing_section(self):
        files = {"a/b/.github/pull_request_template.md": "## What\r\n<!--\n## Hidden\n-->\n```\n# code\n```\n### Tests: ###\n"}
        code, out, _ = self.check("# what\n", files)
        self.assertEqual(code, 1)
        self.assertIn("1 of its 2 sections", out)
        self.assertIn("missing: Tests:", out)
        self.assertNotIn("Hidden", out)
        self.assertEqual(self.check("## What\n## Tests", files)[0], 0)

    def test_one_of_several_templates_is_enough(self):
        files = {"a/b/.github/PULL_REQUEST_TEMPLATE/bug.md": "# Bug\n# Cause", "a/b/.github/PULL_REQUEST_TEMPLATE/feature.md": "# Feature"}
        self.assertEqual(self.check("# Feature", files)[0], 0)
        self.assertIn("bug.md", self.check("# Bug", files)[1])

    def test_no_template_or_no_headings(self):
        self.assertEqual(self.check("x", {})[0], 0)
        self.assertEqual(self.check("x", {"a/b/PULL_REQUEST_TEMPLATE.md": "Say why."})[0], 2)


class All(unittest.TestCase):
    def test_runs_every_check(self):
        project = Project({"a/b/PULL_REQUEST_TEMPLATE.md": "# Why"}, [Stats().dated("2026-01-03T00:00:00Z")] * 5)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "body.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("# Why")
            code, out, _ = run(["all", "a/b", path, "word"], project)
            self.assertEqual(code, 0)
            for title in ("Rules", "Stats", "Template", "Length", "Search"):
                self.assertIn(f"== {title} ==", out)
            self.assertNotIn("== Search ==", run(["all", "a/b", path], project)[1])
            with open(path, "w", encoding="utf-8") as f:
                f.write("no headings")
            self.assertEqual(run(["all", "a/b", path], project)[0], 1)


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
