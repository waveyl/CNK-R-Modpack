import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import httpx

from modzh.build import archive
from modzh.extract import scan
from modzh.files import Error, encode
from modzh.paratranz import ParaTranz, pull, sync
from tests.shared import Workspace, fixture, row


class Platform(Workspace):
    def api(self, handler):
        client = httpx.Client(transport=httpx.MockTransport(handler))
        self.addCleanup(client.close)
        return ParaTranz(client, "test-token")

    def test_project_note_is_independent_append_only_and_idempotent(self):
        project = {"desc": "保留原文\n现有说明", "name": "原有名称"}
        writes = []

        def service(req):
            self.assertEqual(req.url.path, "/api/projects/2240")
            if req.method == "PUT":
                change = json.loads(req.content)
                self.assertEqual(change, {"desc": "保留原文\n现有说明\n\n补充说明"})
                writes.append(change)
                project.update(change)
            return httpx.Response(200, json=project)

        api = self.api(service)
        with patch("modzh.cli.ParaTranz", return_value=api):
            self.cli("revise", "--append-note", "补充说明")
            self.cli("revise", "--append-note", " ", "--apply", status=1)
            self.cli("revise", "--mod", "A", "--append-note", "补充说明", "--apply", status=1)
            self.assertFalse(writes)
            with patch.object(api, "description", side_effect=["旧说明", "已有修改"]):
                self.cli("revise", "--append-note", "补充说明", "--apply", status=1)
            self.assertFalse(writes)
            self.cli("revise", "--append-note", "补充说明", "--apply")
            self.cli("revise", "--append-note", "补充说明", "--apply")
            self.assertTrue(self.data("dist/revisions.json")["verified"])
            self.assertEqual(len(writes), 1)

    def test_incremental_and_idempotent(self):
        current = [row("acorn", "已经二校", stage=5, key="legacy"), row("removed", "旧", stage=9)]
        requests = []

        def service(req):
            requests.append(req)
            self.assertEqual(req.headers["Authorization"], "Bearer test-token")
            self.assertIn("/projects/2240/", req.url.path)
            if req.url.path.endswith("/files"):
                self.assertEqual(req.method, "GET")
                return httpx.Response(200, json=[{"id": 2, "name": "测试 Mod.json"}])
            self.assertTrue(req.url.path.endswith("/strings"))
            if req.method == "GET":
                self.assertEqual(req.url.params["file"], "2")
                self.assertEqual(req.url.params["mode"], "4")
                page = int(req.url.params["page"])
                return httpx.Response(
                    200,
                    json={
                        "page": page,
                        "pageCount": len(current),
                        "rowCount": len(current),
                        "results": [current[page - 1]],
                    },
                )
            self.assertEqual(req.method, "POST")
            new = json.loads(req.content)
            self.assertEqual(new["file"], 2)
            self.assertEqual(new["translation"], "")
            self.assertNotIn("stage", new)
            self.assertTrue(new["context"])
            current.append(new)
            return httpx.Response(201, json=new)

        api = self.api(service)
        mod = scan(self.folder)
        preview = sync(self.root, [mod], link="", api=api, dry_run=True)[mod.name]
        self.assertEqual(len(requests), 3)
        self.assertEqual({r["original"] for r in preview["new"]}, {"Test Mod", "Welcome"})
        self.assertEqual(preview["obsolete"][0]["original"], "removed")
        self.assertEqual(len(current), 2)
        sync(self.root, [mod], link="", api=api, dry_run=False)
        result = sync(self.root, [mod], link="", api=api, dry_run=False)
        self.assertEqual(len(current), 4)
        self.assertFalse(result[mod.name]["new"])
        self.assertEqual([r["stage"] for r in current[:2]], [5, 9])
        self.assertEqual(current[0]["translation"], "已经二校")

    def test_legacy_newlines_do_not_create_duplicates_or_mutate_remote(self):
        (self.folder / "text.json").write_bytes(
            encode([{"type": "ITEM", "name": "one\ntwo", "id": "t"}])
        )
        current = row("one\ntwo", r"一\n二", stage=5)
        current.update(original=r"one\ntwo", context="位于 /Kenan-Structured-Modpack/test/a.json")
        remote = [row("acorn"), row("acorns"), row("Test Mod"), row("Welcome"), current]

        def service(req):
            self.assertEqual(req.method, "GET")
            if req.url.path.endswith("/files"):
                return httpx.Response(200, json=[{"name": "测试 Mod.json", "id": 1}])
            return httpx.Response(200, json={"pageCount": 1, "results": remote})

        result = sync(self.root, [scan(self.folder)], link="", api=self.api(service), dry_run=False)
        self.assertEqual(result["测试 Mod"]["new"], [])
        self.assertEqual(
            result["测试 Mod"]["obsolete"], [{"key": row("acorns")["key"], "original": "acorns"}]
        )

    def test_historical_plural_only_adds_missing_singular(self):
        legacy = row("acorns", "橡实", key="legacy-plural", stage=5)
        current = [legacy, row("Test Mod"), row("Welcome")]
        writes = []

        def service(req):
            if req.method == "GET":
                if req.url.path.endswith("/files"):
                    return httpx.Response(200, json=[{"id": 2, "name": "测试 Mod.json"}])
                return httpx.Response(200, json={"pageCount": 1, "results": current})
            self.assertEqual(req.method, "POST")
            added = json.loads(req.content)
            writes.append(added)
            current.append(added)
            return httpx.Response(201, json=added)

        api = self.api(service)
        mod = scan(self.folder)
        for dry_run in (True, False, False):
            report = sync(self.root, [mod], link="", api=api, dry_run=dry_run)[mod.name]
            self.assertEqual(report["plural_reviews"][0]["plural"], legacy)
            self.assertEqual(len(writes), 0 if dry_run else 1)
        self.assertEqual(writes[0]["original"], "acorn")
        self.assertEqual(writes[0]["translation"], "")
        self.assertIn("复数原文 · acorns", writes[0]["context"])

    def test_sync_leaves_seeded_mod_for_manual_import(self):
        def service(req):
            self.assertEqual(req.method, "GET")
            self.assertTrue(req.url.path.endswith("/files"))
            return httpx.Response(200, json=[])

        for dry in (True, False):
            mod = scan(self.folder)
            result = sync(self.root, [mod], link="", api=self.api(service), dry_run=dry)
            self.assertTrue(result[mod.name]["needs_initial_import"])
            self.assertEqual(len(result[mod.name]["new"]), 3)

    def test_new_mod_created_once(self):
        self.snapshot.unlink()
        calls = []

        def service(req):
            calls.append(req.method)
            self.assertTrue(req.url.path.endswith("/files"))
            if req.method == "GET":
                return httpx.Response(200, json=[])
            self.assertIn("multipart/form-data", req.headers["Content-Type"])
            self.assertIn('filename="测试 Mod.json"'.encode(), req.content)
            self.assertIn(b'"stage": 0', req.content)
            self.assertIn(b'"original": "acorn"', req.content)
            self.assertNotIn(b'"original": "acorns"', req.content)
            self.assertIn("复数原文 · acorns".encode(), req.content)
            self.assertNotIn("橡子".encode(), req.content)
            return httpx.Response(200, json={"id": 5})

        sync(self.root, [scan(self.folder)], link="", api=self.api(service), dry_run=False)
        self.assertEqual(calls, ["GET", "POST"])

    def test_pull_selective_and_redirect(self):
        original = encode([row("acorn", "橡实", stage=3), row("Welcome", "欢迎", stage=0)])
        data = archive(
            {
                "utf8/测试 Mod.json": original,
                "utf8/../outside.json": b"{}",
                "utf8/unrelated.json": b"nonsense",
                "utf8\\unrelated.json": b"also unrelated",
            }
        )

        def service(req):
            if req.url.host == "paratranz.cn":
                return httpx.Response(302, headers={"Location": "https://cdn.example/archive.zip"})
            self.assertNotIn("Authorization", req.headers)
            return httpx.Response(200, content=data)

        pull(self.root, [self.folder.name], self.api(service))
        self.assertEqual(self.snapshot.read_bytes(), original)
        self.assertFalse((self.root / "outside.json").exists())
        self.assertFalse((self.root / "translations/unrelated.json").exists())
        self.cli("build")
        meta = json.loads(self.package()["mods/测试 Mod/modinfo.json"])[0]
        self.assertEqual(meta["description"], "欢迎")
        self.assertEqual(
            self.package("dist/translations.zip")["translations/测试 Mod.json"], original
        )

    def test_pull_rejects_partial_or_bad_snapshots(self):
        fixture(self.root, "second")
        previous = self.snapshot.read_bytes()
        good = encode([row("acorn", "新", stage=5)])
        name = "utf8/测试 Mod.json"
        for content in [
            b"not zip",
            archive({name: good}),
            archive({name: good, "utf8\\测试 Mod.json": good, "utf8/second.json": good}),
            archive({name: good, "utf8/second.json": b"bad"}),
            archive({name: good, "utf8/second.json": b"[]"}),
        ]:
            api = self.api(lambda r, data=content: httpx.Response(200, content=data))
            with self.assertRaises(Error):
                pull(self.root, [self.folder.name, "second"], api)
            self.assertEqual(self.snapshot.read_bytes(), previous)

    def test_http_error_no_stale_build_or_repeated_write(self):
        previous = self.snapshot.read_bytes()
        with self.assertRaisesRegex(Error, "401"):
            pull(self.root, [self.folder.name], self.api(lambda r: httpx.Response(401)))
        self.assertEqual(self.snapshot.read_bytes(), previous)
        self.snapshot.unlink()
        writes = []

        def fail(req):
            if req.method == "POST":
                writes.append(req)
                raise httpx.ReadTimeout("response lost")
            return httpx.Response(200, json=[])

        with self.assertRaisesRegex(Error, "ReadTimeout"):
            sync(self.root, [scan(self.folder)], link="", api=self.api(fail), dry_run=False)
        self.assertEqual(len(writes), 1)

    def test_rate_limit_and_broken_pagination(self):
        calls = []

        def service(req):
            calls.append(req)
            if len(calls) == 1:
                return httpx.Response(429, headers={"Retry-After": "1"})
            if req.url.path.endswith("/files"):
                return httpx.Response(200, json=[{"name": "测试 Mod.json", "id": 7}])
            return httpx.Response(200, json={"pageCount": 1, "results": [], "rowCount": 4})

        with patch("modzh.paratranz.time.sleep") as wait, self.assertRaises(Error):
            sync(self.root, [scan(self.folder)], link="", api=self.api(service), dry_run=False)
        wait.assert_called_once_with(1)
        self.assertTrue(all(r.method == "GET" for r in calls))

    def test_push_sync_only_sees_changed_mods_and_skips_removed_folders(self):
        fixture(self.root, "unchanged")
        files = "mods/测试 Mod/items.json\0mods/removed/a.json\0".encode()
        with (
            patch("modzh.cli.subprocess.check_output", return_value=files),
            patch("modzh.cli.source_link", return_value=""),
            patch("modzh.cli.ParaTranz") as api,
        ):
            api.return_value.files.return_value = {}
            self.cli("sync", "--changed-since", "b" * 40)
            self.assertEqual(list(self.data("dist/sync.json")), ["测试 Mod"])
            api.return_value.append.assert_not_called()
            self.cli("sync", "--changed-since", "", status=1)

    def test_pr_preview_has_no_network(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("os.environ", {**os.environ, "PARATRANZ_TOKEN": ""}),
            patch("httpx.Client", side_effect=AssertionError("network")),
        ):
            fixture(Path(temp), "removed")
            self.cli("sync", "--dry-run", "--baseline", temp)
            report = self.data("dist/sync.json")
            self.assertTrue(report["removed"]["removed_mod"])
            self.assertEqual(len(report["测试 Mod"]["new"]), 3)
            self.cli("sync", "--baseline", temp, status=1)
