import json
import unittest
from unittest.mock import patch

from ci.prepared import list_caches, select

REFS = {"refs/heads/main", "refs/heads/topic"}
HASH = "a" * 64
SHA = "b" * 40
OLD = "2026-12-22-2325"
NEW = "2026-12-23-0228"


def kit(version, branch="main", fingerprint=HASH, commit=SHA):
    return {
        "ref": f"refs/heads/{branch}",
        "key": f"cdda-ubuntu24-x64-{version}-{commit}-{fingerprint}",
    }


@patch("ci.prepared.resolve", return_value={"commit": SHA})
class PreparedTest(unittest.TestCase):
    def test_latest_matching_kit_across_pages_and_visible_branches(self, resolve):
        newest = kit(NEW, "topic")
        pages = [
            {"actions_caches": [kit("2026-12-23-0750", "other"), kit(OLD)]},
            {"actions_caches": [kit("2026-12-23-0420", fingerprint="c" * 64), newest]},
        ]
        with patch("ci.prepared.subprocess.check_output", return_value=json.dumps(pages)):
            result = select(list_caches("org/repo"), "", REFS, HASH)
        self.assertEqual(result, {"version": NEW, "commit": SHA, "key": newest["key"]})
        resolve.assert_called_once_with(NEW)

    def test_requested_version_on_default_branch(self, resolve):
        for requested in (OLD, f" cdda-experimental-{OLD} "):
            result = select([kit(NEW, "topic"), kit(OLD)], requested, REFS, HASH)
            self.assertEqual(result["key"], kit(OLD)["key"])
            resolve.assert_called_with(OLD)

    def test_no_fallback_to_other_versions_or_upstream(self, resolve):
        invalid = {**kit(NEW), "key": kit(NEW)["key"] + "-extra"}
        for caches, requested in (
            ([], ""),
            ([kit(OLD)], NEW),
            ([kit(NEW, "other"), kit(NEW, fingerprint="d" * 64), invalid], ""),
            ([kit(OLD)], "cdda-experimental-"),
            ([kit(OLD)], "latest"),
        ):
            with self.subTest(requested=requested, caches=caches), self.assertRaises(ValueError):
                select(caches, requested, REFS, HASH)
        resolve.assert_not_called()

    def test_cached_commit_must_match_the_published_tag(self, resolve):
        with self.assertRaisesRegex(ValueError, "提交不符"):
            select([kit(OLD), kit(NEW, commit="c" * 40)], "", REFS, HASH)
        resolve.assert_called_once_with(NEW)
