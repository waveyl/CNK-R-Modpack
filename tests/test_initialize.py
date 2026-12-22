import json
from email import policy
from email.parser import BytesParser

import httpx

from ci.initialize import initialize, snapshot
from modzh.files import Error, encode
from modzh.paratranz import ParaTranz
from tests.shared import Workspace, row


class InitialImport(Workspace):
    def setUp(self):
        super().setUp()
        self.name = self.folder.name
        self.target = self.snapshot.name
        self.old = "old.json"
        self.items = [
            row("Test Mod", "测试", stage=3),
            row("Welcome", "欢迎", stage=0),
            row("acorn", "", stage=-1),
        ]
        self.snapshot.write_bytes(encode(self.items))
        self.remote = {self.old: [self.items[0].copy(), self.items[2], row("removed")]}
        self.writes = []
        self.create_status = 200
        client = httpx.Client(transport=httpx.MockTransport(self.service))
        self.addCleanup(client.close)
        self.api = ParaTranz(client, "test-token")

    def service(self, req):
        if req.method == "GET" and req.url.path.endswith("/files"):
            files = [{"name": k, "id": i} for i, k in enumerate(self.remote, 1)]
            return httpx.Response(200, json=files)
        if req.method == "GET" and req.url.path.endswith("/strings"):
            self.assertEqual(req.url.params["mode"], "4")
            name = list(self.remote)[int(req.url.params["file"]) - 1]
            rows = list(reversed(self.remote[name]))
            return httpx.Response(200, json={"pageCount": 1, "results": rows})
        self.assertEqual(req.method, "POST")
        self.assertTrue(req.url.path.endswith("/files"))
        content_type = req.headers["Content-Type"]
        form = BytesParser(policy=policy.default).parsebytes(
            f"Content-Type: {content_type}\r\n\r\n".encode() + req.content
        )
        self.assertEqual(form.get_content_type(), "multipart/form-data")
        (part,) = form.iter_parts()
        self.assertEqual(part.get_param("name", header="content-disposition"), "file")
        self.assertEqual(part.get_filename(), self.target)
        self.assertEqual(part.get_content_type(), "application/json")
        items = json.loads(part.get_payload(decode=True))
        self.assertNotIn(self.target, self.remote)
        self.writes.append(items)
        self.remote[self.target] = items
        return httpx.Response(self.create_status, json={"file": {"id": len(self.remote)}})

    def run_import(self, confirmation=""):
        return initialize(self.root, self.api, self.name, self.old, confirmation)

    def test_preview_then_create_then_only_read_back(self):
        old = encode(self.remote[self.old])
        preview = self.run_import()
        self.assertFalse(self.writes)
        self.assertEqual(preview["comparison"]["shared"], 2)
        self.assertEqual(preview["comparison"]["only_remote"], [row("removed")["key"]])
        for first in (True, False):
            report = self.run_import(preview["confirmation"])
            self.assertIs(report["created"], first)
            self.assertTrue(report["previous_unchanged"])
            self.assertEqual(report["remote_sha256"], report["snapshot_sha256"])
            self.assertEqual(report["remote_stages"], {-1: 1, 0: 1, 3: 1})
        self.assertEqual(len(self.writes), 1)
        actual = {r["key"]: r for r in self.remote[self.target]}
        for row_in in self.items:
            saved = actual[row_in["key"]]
            self.assertEqual({k: saved[k] for k in row_in}, row_in)
            self.assertTrue(saved["context"])
        self.assertEqual(encode(self.remote[self.old]), old)
        self.assertEqual(self.snapshot.read_bytes(), encode(self.items))

    def test_server_error_after_creation_does_not_repeat_upload(self):
        preview = self.run_import()
        self.create_status = 500
        with self.assertRaisesRegex(Error, "HTTP 500"):
            self.run_import(preview["confirmation"])
        self.assertEqual(len(self.writes), 1)
        report = self.run_import()
        self.assertFalse(report["created"])
        self.assertTrue(report["previous_unchanged"])
        self.assertEqual(report["remote_sha256"], report["snapshot_sha256"])
        self.assertEqual(len(self.writes), 1)

    def test_exact_html_escaping_is_allowed_only_in_context(self):
        self.items[1]["context"] = "Keep <angle_brackets> & literal &lt;\nsource"
        self.snapshot.write_bytes(encode(self.items))
        current = snapshot(self.root, self.name)
        key = self.items[1]["key"]
        remote = current[key]
        self.remote[self.target] = list(current.values())
        escaped = "Keep &lt;angle_brackets&gt; &amp; literal &amp;lt;\nsource"
        remote["context"] = escaped
        report = self.run_import()
        self.assertEqual(report["escaped_contexts"], [key])
        self.assertNotEqual(report["remote_sha256"], report["snapshot_sha256"])
        self.assertEqual(report["verified_sha256"], report["snapshot_sha256"])
        self.assertEqual(report["verification"]["changed"]["context"], [])
        remote["context"] = escaped + " changed"
        self.remote[self.target].append(row("historic"))
        check = self.run_import()["verification"]
        self.assertEqual(check["changed"]["context"], [key])
        self.assertEqual(check["only_remote"], [row("historic")["key"]])
        for field, changed in (("original", "&lt;Welcome&gt;"), ("translation", "欢迎&lt;")):
            before = remote[field]
            remote[field] = changed
            with self.assertRaisesRegex(Error, "回读不一致"):
                self.run_import()
            report = self.data("dist/initial-catalog.json")
            self.assertEqual(report["verification"]["changed"][field], [key])
            remote[field] = before
        self.assertFalse(self.writes)

    def test_alignment_and_unrelated_drift_need_no_manual_edits(self):
        items = [self.items[2], row("unused", "旧"), self.items[0]]
        self.snapshot.write_bytes(encode(items))
        preview = self.run_import()
        self.assertEqual(preview["new_originals"], [row("Welcome")["key"]])
        self.assertEqual(preview["ignored_obsolete"], [row("unused")["key"]])
        self.assertFalse(self.writes)
        self.remote[self.old].append(row("unrelated", "其他"))
        self.remote[self.old][0]["context"] = "new location"
        items[2]["context"] = "the source moved"
        self.snapshot.write_bytes(encode(items[::-1]))
        self.run_import(preview["confirmation"])
        self.assertEqual(len(self.writes), 1)
        imported = {r["original"]: r for r in self.writes[0]}
        self.assertEqual(imported.keys(), {"Welcome", "Test Mod", "acorn"})
        self.assertEqual(imported["Welcome"]["translation"], "")
        self.assertEqual(imported["Welcome"]["stage"], 0)
        self.assertEqual(imported["Test Mod"]["stage"], 3)
        self.assertEqual(self.snapshot.read_bytes(), encode(items[::-1]))

    def test_missing_live_translation_is_not_replaced_by_an_empty_row(self):
        self.remote[self.old].append(row("Welcome", "已有人翻译"))
        self.snapshot.write_bytes(encode([self.items[0], self.items[2]]))
        with self.assertRaisesRegex(Error, "已有译文"):
            self.run_import()
        self.assertFalse(self.writes)

    def test_remote_cannot_omit_an_expected_key(self):
        self.remote[self.target] = self.items[1:]
        with self.assertRaisesRegex(Error, "回读不一致"):
            self.run_import()
        self.assertFalse(self.writes)

    def test_source_or_snapshot_changed_after_preview(self):
        preview = self.run_import()
        self.remote[self.old][0]["translation"] = "平台新译文"
        with self.assertRaisesRegex(Error, "确认值不匹配"):
            self.run_import(preview["confirmation"])
        preview = self.run_import()
        self.snapshot.write_bytes(encode([*self.items[:1], row("Welcome", "修改"), self.items[2]]))
        with self.assertRaisesRegex(Error, "确认值不匹配"):
            self.run_import(preview["confirmation"])
        self.assertFalse(self.writes)

    def test_different_previous_stage_or_original_blocks_import(self):
        item = self.remote[self.old][0]
        for field, value in (("stage", 5), ("original", "Another mod")):
            before = item[field]
            item[field] = value
            with self.assertRaisesRegex(Error, "共有键"):
                self.run_import()
            item[field] = before
        self.assertFalse(self.writes)

    def test_existing_mismatch_is_reported_and_never_repaired_in_place(self):
        self.remote[self.target] = list(snapshot(self.root, self.name).values())
        draft = next(r for r in self.remote[self.target] if r["stage"] == 0)
        draft["stage"] = 1
        with self.assertRaisesRegex(Error, "回读不一致"):
            self.run_import()
        result = self.data("dist/initial-catalog.json")
        self.assertEqual(result["verification"]["changed"]["stage"], [draft["key"]])
        self.assertFalse(self.writes)

    def test_invalid_sources_fail_before_writing(self):
        for reference in ("missing.json", self.target):
            with self.assertRaisesRegex(Error, "旧文件"):
                initialize(self.root, self.api, self.name, reference)
        self.remote[self.target.upper()] = []
        with self.assertRaisesRegex(Error, "大小写"):
            self.run_import()
        for items in (
            [],
            [row("unrelated")],
            [self.items[0], row("Welcome", "欢迎 %s"), self.items[2]],
        ):
            self.snapshot.write_bytes(encode(items))
            with self.assertRaisesRegex(Error, "没有共有键|格式不一致"):
                self.run_import()
        self.assertFalse(self.writes)
