import json
import subprocess
from unittest.mock import patch

import httpx

from modzh.catalog import read_rows
from modzh.files import Error, encode
from modzh.paratranz import ParaTranz
from modzh.revise import changes, hide_changes, revise
from tests.shared import Workspace, fixture, row


class Revisions(Workspace):
    def setUp(self):
        super().setUp()
        self.before = self.data(self.snapshot)
        self.after = [
            row("Welcome", "欢迎"),
            {**self.before[0], "translation": "橡实"},
            {**self.before[1], "translation": "旧复数不应回填"},
            {**self.before[2], "context": "source moved", "extra": True},
        ]
        self.remote = [
            {**self.before[0], "id": 11, "fileId": 7},
            {**row("Welcome"), "id": 12, "file": {"id": 7}},
            {**self.before[2], "id": 13, "translation": "他人的修改", "stage": 3},
        ]
        self.writes = []
        self.hiding = False
        client = httpx.Client(transport=httpx.MockTransport(self.service))
        self.addCleanup(client.close)
        self.api = ParaTranz(client, "test-token")

    def service(self, req):
        if req.url.path.endswith("/files"):
            self.assertEqual(req.method, "GET")
            return httpx.Response(200, json=[{"name": self.snapshot.name, "id": 7}])
        self.assertTrue(req.url.path.endswith("/strings"))
        if req.method == "GET":
            self.assertEqual(req.url.params["file"], "7")
            return httpx.Response(200, json={"pageCount": 1, "results": self.remote[::-1]})
        self.assertEqual(req.method, "PUT")
        payload = json.loads(req.content)
        self.assertEqual(payload["op"], "edit")
        by_id = {r["id"]: r for r in self.remote}
        ids = []
        for item in payload["items"]:
            target = by_id[item["id"]]
            if self.hiding:
                self.assertEqual(item, {"id": target["id"], "stage": -1})
            else:
                self.assertEqual(item.keys(), {"id", "translation", "stage"})
                self.assertEqual(target["stage"], item["stage"])
            ids.append(item["id"])
            target.update(item)
        self.writes.append(ids)
        return httpx.Response(200, json=ids[::-1])

    def edits(self, current=None):
        before = read_rows(self.before, "before")
        after = read_rows(self.after, "after")
        latest = after if current is None else read_rows(current, "latest")
        return changes(self.folder, before, after, latest)

    def apply(self, files=None):
        if files is None:
            files = {self.snapshot.name: self.edits()}
        with patch("modzh.revise.commit_changes", return_value=("a" * 40, files)):
            revise(self.root, self.api, "", apply=True)

    def git(self, *args):
        return (
            subprocess.check_output(
                [
                    "git",
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.invalid",
                    "-c",
                    "commit.gpgSign=false",
                    "-c",
                    "core.autocrlf=false",
                    *args,
                ],
                cwd=self.root,
            )
            .decode()
            .strip()
        )

    def test_select_a_real_commit_preview_apply_and_rerun(self):
        git = self.git
        git("init", "-q")
        git("add", "--", "translations")
        git("commit", "-qm", "base")
        self.snapshot.write_bytes(encode(self.after))
        fixture(self.root, "new-file")
        git("add", "--", "translations")
        git("commit", "-qm", "translations")
        sha = git("rev-parse", "HEAD")
        self.snapshot.write_bytes(encode(self.after[::-1]))
        git("commit", "-qam", "reorder")
        with patch("modzh.cli.ParaTranz", return_value=self.api):
            self.cli("revise", "--apply")  # Only a reordering at HEAD.
            self.cli("revise", "--commit", sha)
            self.assertFalse(self.writes)
            report = self.data("dist/revisions.json")
            self.assertEqual(report["planned"], 2)
            self.assertFalse(report["verified"])
            for _ in range(2):
                self.cli("revise", "--commit", sha, "--mod", self.folder.name, "--apply")
            self.assertEqual(self.writes, [[12, 11]])
            report = self.data("dist/revisions.json")
            self.assertTrue(report["verified"])
            self.assertEqual(report["planned"], 0)
            self.assertEqual(
                [(r["translation"], r["stage"]) for r in self.remote],
                [("橡实", 5), ("欢迎", 0), ("他人的修改", 3)],
            )
            self.cli("revise", "--commit", "HEAD~1", "--apply", status=1)

    def test_no_writes_on_conflict_or_ambiguous_identity(self):
        original = self.remote[0]
        for field, value in (
            ("translation", "其他改译"),
            ("stage", 3),
            ("original", "different"),
            ("id", 12),
            ("id", True),
            ("fileId", 8),
            ("file", {"id": 6}),
        ):
            self.remote[0] = {**original, field: value}
            with self.subTest(field=field, value=value), self.assertRaises(Error):
                self.apply()
        for field in ("stage", "translation", "id"):
            self.remote[0] = {k: v for k, v in original.items() if k != field}
            with self.assertRaises(Error):
                self.apply()
        self.remote[0] = original
        with self.assertRaisesRegex(Error, "缺少"):
            self.apply({self.snapshot.name: self.edits(), "missing.json": self.edits()})
        self.remote.pop(0)
        with self.assertRaisesRegex(Error, "缺少"):
            self.apply()
        self.assertFalse(self.writes)

    def test_only_valid_changes_to_active_translations(self):
        with self.assertRaisesRegex(Error, "后续修改"):
            self.edits(self.before)
        edited = self.after[1]
        for field, value in (("stage", 3), ("translation", "  "), ("translation", "错误 %s")):
            self.after[1] = {**edited, field: value}
            with self.assertRaises(Error):
                self.edits()
        for stage in (9, -1):
            self.before[0]["stage"] = stage
            self.after[1] = {**edited, "stage": stage}
            with self.assertRaisesRegex(Error, "隐藏、锁定"):
                self.edits()

    def test_unrelated_metadata_and_status_do_not_block_a_revision(self):
        self.remote[2].update(stage=100, context="changed", metadata="new")
        self.apply()
        self.assertEqual(self.writes, [[12, 11]])
        self.assertEqual(self.remote[2]["translation"], "他人的修改")

    def hide_commit(self):
        self.hiding = True
        self.before[2].update(translation="Test Mod", stage=1)
        self.snapshot.write_bytes(encode(self.before))
        self.git("init", "-q")
        self.git("add", "translations")
        self.git("commit", "-qm", "base")
        self.after = [
            self.before[0],
            self.before[1],
            {**self.before[2], "stage": -1},
            row("Welcome", stage=-1),
        ]
        self.snapshot.write_bytes(encode(self.after))
        self.git("commit", "-qam", "hide two")
        self.remote[2].update(translation="", stage=0)

    def test_hide_is_explicit_status_only_and_resumable(self):
        self.hide_commit()
        self.remote[1]["stage"] = -1
        with patch("modzh.cli.ParaTranz", return_value=self.api):
            self.cli("revise", "--apply")
            self.cli("revise", "--hide")
            result = self.data("dist/revisions.json")
            self.assertEqual(result["planned"], 1)
            self.assertFalse(result["verified"])
            self.assertFalse(self.writes)
            for _ in range(2):
                self.cli("revise", "--hide", "--apply")
        self.assertEqual(self.writes, [[13]])
        self.assertTrue(self.data("dist/revisions.json")["verified"])
        self.assertEqual([r["translation"] for r in self.remote], ["橡子", "", ""])
        self.assertEqual([r["stage"] for r in self.remote], [5, -1, -1])

    def test_hide_stops_on_live_edits_and_preserves_prior_work(self):
        self.hide_commit()
        for new in ({"translation": "欢迎"}, *({"stage": i} for i in [1, 2, 3, 5, 9])):
            self.remote[1] = {**row("Welcome"), "id": 12, **new}
            with self.subTest(new=new), self.assertRaises(Error):
                revise(self.root, self.api, "", apply=True, hide=True)
        self.assertFalse(self.writes)
        self.remote[1] = {**row("Welcome"), "id": 12}
        self.remote[2].update(translation="Test Mod", stage=1)

        def race(ids):
            ParaTranz.hide_strings(self.api, ids)
            self.remote[1].update(translation="新译")

        with (
            patch("modzh.revise.EDIT_LIMIT", 1),
            patch.object(self.api, "hide_strings", side_effect=race),
            self.assertRaises(Error),
        ):
            revise(self.root, self.api, "", apply=True, hide=True)
        self.assertEqual(self.writes, [[13]])
        self.assertEqual(self.remote[2]["translation"], "Test Mod")
        self.assertFalse(self.data("dist/revisions.json")["verified"])
        self.remote[1].update(translation="")
        revise(self.root, self.api, "", apply=True, hide=True)
        self.assertEqual(self.writes, [[13], [12]])

    def test_hide_requires_a_current_active_untranslated_transition(self):
        def plan(old, new, latest):
            return hide_changes(
                self.folder,
                read_rows([old], "old"),
                read_rows([new], "new"),
                read_rows([latest], "current"),
            )

        original = row("Welcome")
        hidden = row("Welcome", stage=-1)
        self.assertFalse(plan(hidden, hidden, hidden))
        self.assertFalse(plan(original, original, hidden))
        for old in (row("Welcome", "欢迎"), *(row("Welcome", stage=i) for i in (2, 3, 5, 9))):
            with self.assertRaises(Error):
                plan(old, hidden, hidden)
        self.assertFalse(plan(original, hidden, original))
        with self.assertRaises(Error):
            plan(original, {**hidden, "translation": "编辑"}, hidden)
        with self.assertRaises(Error):
            plan(row("Gone"), row("Gone", stage=-1), row("Gone", stage=-1))
        for ids in ([], [False], [0], [2, 2], list(range(1, 1002))):
            with self.assertRaises(Error):
                self.api.hide_strings(ids)
        self.assertFalse(self.writes)

    def test_hide_reports_all_conflicts_before_writing(self):
        self.hide_commit()
        self.remote[2].update(stage=3, translation="保留人工译文")
        self.remote.pop(1)
        with self.assertRaisesRegex(Error, "2 条隐藏冲突"):
            revise(self.root, self.api, "", apply=True, hide=True)
        report = self.data("dist/revisions.json")
        self.assertEqual([r["reason"] for r in report["conflicts"]], ["changed", "missing"])
        self.assertNotIn("保留人工译文", str(report))
        self.assertFalse(self.writes)

    def test_recheck_before_next_batch_and_resume_after_interruption(self):
        def write(batch):
            ParaTranz.edit_translations(self.api, batch)
            self.remote[0]["translation"] = "在第一批后更新"

        with (
            patch("modzh.revise.EDIT_LIMIT", 1),
            patch.object(self.api, "edit_translations", side_effect=write),
            self.assertRaisesRegex(Error, "其他人"),
        ):
            self.apply()
        self.assertEqual(self.writes, [[12]])
        self.remote[0]["translation"] = self.before[0]["translation"]
        self.apply()
        self.assertEqual(self.writes, [[12], [11]])

    def test_unconfirmed_response_or_no_change_on_readback_stops_the_run(self):
        def respond(method, path, **kwargs):
            if method == "PUT":
                return httpx.Response(200, json=ids)
            return ParaTranz.request(self.api, method, path, **kwargs)

        for ids in ([12], [11, 12]):
            with (
                patch.object(self.api, "request", side_effect=respond),
                self.assertRaisesRegex(Error, "更新 ID|回读"),
            ):
                self.apply()
            self.assertFalse(self.data("dist/revisions.json")["verified"])
