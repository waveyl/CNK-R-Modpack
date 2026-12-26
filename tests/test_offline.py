import json
import os
import zipfile
from io import BytesIO
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from modzh.build import archive
from modzh.catalog import match, term_key, validate
from modzh.extract import Term, scan
from modzh.files import encode
from tests.shared import Workspace, fixture, row


class Offline(Workspace):
    def test_base_matches_keep_scope_and_locations_without_editing(self):
        items = self.folder / "items.json"
        base = self.data(items)
        base[0]["name"]["ctxt"] = "food"
        items.write_bytes(encode(base))
        original = encode([row("Test Mod", "Test Mod", stage=3), row("Welcome", "欢迎")])
        self.snapshot.write_bytes(original)
        language = self.root / "sample.mo"
        language.write_bytes(b"")
        with patch("modzh.cli.gettext.GNUTranslations") as mo:
            mo.return_value.npgettext.return_value = "橡子"
            self.cli("check", "--base-mo", str(language))
            mo.return_value.npgettext.assert_called_once_with("food", "acorn", "acorns", 1)
            mo.return_value.gettext.assert_not_called()
        matches = self.data("dist/base-matches.json")[self.folder.name]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["base"], "橡子")
        self.assertEqual(matches[0]["scope"], "food")
        self.assertEqual(len(matches[0]["locations"]), 2)
        self.assertEqual(self.snapshot.read_bytes(), original)

    def test_build_roundtrip(self):
        def inputs():
            return {
                p: p.read_bytes()
                for p in self.root.rglob("*")
                if p.is_file() and "dist" not in p.parts
            }

        before = inputs()
        self.cli("build", "--version", "2026-12-12-0708")
        files = self.package()
        expected = before[self.folder / "items.json"].replace(
            b'{ "str": "acorn", "str_pl": "acorns" }', '{"str_sp": "橡子"}'.encode()
        )
        self.assertEqual(files["mods/测试 Mod/items.json"], expected)
        self.assertEqual(files["mods/测试 Mod/贴图.png"], bytes(range(256)))
        self.assertEqual(files["适配版本.txt"], b"2026-12-12-0708\n")
        self.assertEqual(
            self.package("dist/translations.zip")["translations/测试 Mod.json"],
            self.snapshot.read_bytes(),
        )
        report = self.data("dist/report.json")
        self.assertEqual(report["mods"]["测试 Mod"]["coverage"], 0.6667)
        self.assertEqual(report["mods"]["测试 Mod"]["plural_reviews"], [])
        self.cli("build", "--version", "2026-12-12-0708")
        self.assertEqual(report, self.data("dist/report.json"))
        self.assertEqual(before, inputs())

    def test_archive_has_stable_order_metadata_and_standard_compression(self):
        files = {"目录/测试.json": "内容".encode() * 200, "B": b"", "A": bytes(range(256))}
        package = archive(files)
        self.assertEqual(package, archive(dict(reversed(files.items()))))
        with zipfile.ZipFile(BytesIO(package)) as z:
            self.assertEqual(z.namelist(), sorted(files))
            for info in z.infolist():
                self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)
                self.assertEqual(info.external_attr >> 16, 0o100644)
                self.assertEqual(z.read(info), files[info.filename])
        with zipfile.ZipFile(BytesIO(archive({}))) as empty:
            self.assertEqual(empty.namelist(), [])

    def test_single_and_isolation(self):
        fixture(self.root, "second")
        (self.root / "translations/second.json").write_bytes(
            encode([row("acorn", "种子", stage=3)])
        )
        self.cli("build")
        items = json.loads(self.package()["mods/second/items.json"])
        self.assertEqual(items[0]["name"], {"str_sp": "种子"})
        self.cli("build", "--mod", "second")
        self.assertFalse(
            any("测试 Mod" in f for f in self.package("dist/CNK-R-Modpack-second.zip"))
        )
        self.cli("check", "--mod", "../translations", status=1)

    def test_complex_fields(self):
        objs = [
            {
                "type": "talk_topic",
                "id": "T",
                "dynamic_line": {
                    "concatenate": [{"yes": "こんにちは", "no": ["Hello", "你好"]}, "<npcname>"]
                },
                "repeat_responses": [{"response": {"text": "Again", "topic": "T"}}],
            },
            {
                "type": "effect_on_condition",
                "id": "E",
                "effect": [
                    {"u_message": "Result %1$s"},
                    {"u_message": "NO", "snippet": True},
                    {"u_message": {"default_str": "Default", "global_val": "IGNORED"}},
                ],
            },
            {
                "type": "ITEM",
                "id": "A",
                "name": {"str_sp": "A"},
                "description": {"str": "Ignore", "//~": "NO_I18N"},
                "pocket_data": [{"name": "Pocket", "description": "Description"}],
            },
            {"type": "ITEM", "name": "Disabled", "//I18N": False},
            {"type": "mutation", "name": "変身", "transform": {"target": "OTHER"}},
            {"type": "NEW_EXPERIMENTAL_TYPE", "name": "Unknown"},
        ]
        (self.folder / "objects.Json").write_bytes(encode(objs))
        expected = {
            "こんにちは",
            "Hello",
            "你好",
            "Again",
            "Result %1$s",
            "Default",
            "A",
            "Pocket",
            "Description",
            "変身",
        }
        with patch(
            "os.environ", {**os.environ, "GITHUB_REPOSITORY": "owner/repo", "GITHUB_SHA": "a" * 40}
        ):
            self.cli("extract")
        rows = self.data("dist/extract/测试 Mod.json")
        extra = {r["original"] for r in rows} - {"Test Mod", "Welcome", "acorn"}
        self.assertEqual(extra, expected)
        response = next(r for r in rows if r["original"] == "Again")
        self.assertIn("#/0/repeat_responses/0/response/text", response["context"])
        self.assertIn("https://github.com/owner/repo/blob/", response["context"])
        self.assertIn(
            "NEW_EXPERIMENTAL_TYPE", self.data("dist/locations/测试 Mod.json")["warnings"][0]
        )

    def test_palette_keeps_snippet_references_and_translates_both_kinds_of_sign(self):
        signs = {"a": {"snippet": "sign_pool"}, "b": {"signage": "No parking"}}
        objects = [
            {"type": "palette", "id": "signs", "signs": signs},
            {"type": "snippet", "category": "sign_pool", "text": ["Exit", "Entrance"]},
        ]
        (self.folder / "signs.json").write_bytes(encode(objects))
        terms = scan(self.folder).terms
        self.assertNotIn(Term("sign_pool"), terms)
        self.assertIn(Term("Entrance"), terms)
        self.snapshot.write_bytes(encode([row("No parking", "禁止停车"), row("Exit", "出口")]))
        self.cli("build")
        palette, pool = json.loads(self.package()["mods/测试 Mod/signs.json"])
        self.assertEqual(palette["signs"], {"a": signs["a"], "b": {"signage": "禁止停车"}})
        self.assertEqual(pool["text"], ["出口", "Entrance"])

    def test_inherited_shop_lists_preserve_extended_message_paths_and_item_ids(self):
        objects = [
            {
                "type": "shopkeeper_whitelist",
                "id": "shop",
                "copy-from": "shop",
                "message": "Tools only",
                "extend": {"entries": [{"item": "hammer"}, {"item": "saw", "message": "Dull"}]},
            },
            {
                "type": "shopkeeper_blacklist",
                "id": "limits",
                "copy-from": "base",
                "entries": [{"item": "fuel", "message": "No fuel"}],
                "extend": {"entries": [{"item": "oil", "message": "No oil"}]},
            },
        ]
        (self.folder / "shop.json").write_bytes(encode(objects))
        terms = scan(self.folder).terms
        self.assertEqual(terms[Term("Dull")][0].path, (0, "extend", "entries", 1, "message"))
        self.assertNotIn(Term("hammer"), terms)
        self.assertIn(Term("No fuel"), terms)
        self.snapshot.write_bytes(
            encode([row("Tools only", "只收工具"), row("Dull", "太钝了"), row("No oil", "不收油")])
        )
        self.cli("build")
        objects[0]["message"] = "只收工具"
        objects[0]["extend"]["entries"][1]["message"] = "太钝了"
        objects[1]["extend"]["entries"][0]["message"] = "不收油"
        self.assertEqual(json.loads(self.package()["mods/测试 Mod/shop.json"]), objects)

    def test_dimension_messages_and_keyed_graffiti_leave_references_alone(self):
        travel = {
            "u_travel_to_dimension": "other",
            "success_message": "You arrive.",
            "fail_message": {"global_val": "reason", "default_str": "Try again."},
        }
        marks = {"a": {"text": "Stay out"}, "b": {"snippet": "graffiti_pool"}}
        objects = [
            {"type": "effect_on_condition", "id": "trip", "effect": [{"then": [travel]}]},
            {"type": "mapgen", "object": {"graffiti": marks}},
        ]
        (self.folder / "travel.json").write_bytes(encode(objects))
        terms = scan(self.folder).terms
        for key in ("other", "reason", "graffiti_pool"):
            self.assertNotIn(Term(key), terms)
        self.snapshot.write_bytes(
            encode([row("You arrive.", "到了。"), row("Try again.", "再试试。"), row("Stay out", "别进来")])
        )
        self.cli("build")
        travel["success_message"] = "到了。"
        travel["fail_message"]["default_str"] = "再试试。"
        marks["a"]["text"] = "别进来"
        self.assertEqual(json.loads(self.package()["mods/测试 Mod/travel.json"]), objects)

    def test_item_variables_require_an_explicit_list_and_stay_plain_strings(self):
        variables = {"owner": "Alex", "note": "First day", "route": "internal"}
        objects = [
            {
                "type": "item_group",
                "id": "notes",
                "//modzh:translate_variables": ["owner", "note"],
                "items": [{"item": "paper", "variables": [variables]}],
            },
            {
                "type": "item_group",
                "id": "other",
                "entries": [{"item": "paper", "variables": [{"note": "First day"}]}],
            },
        ]
        (self.folder / "notes.json").write_bytes(encode(objects))
        terms = scan(self.folder).terms
        self.assertNotIn(Term("internal"), terms)
        self.assertNotIn(Term("owner"), terms)
        self.assertEqual(len(terms[Term("First day")]), 1)
        self.snapshot.write_bytes(encode([row("First day", "“第一天”"), row("Alex", "亚历克斯")]))
        self.cli("build")
        variables.update(note="“第一天”", owner="亚历克斯")
        self.assertEqual(json.loads(self.package()["mods/测试 Mod/notes.json"]), objects)
        objects[0]["//modzh:translate_variables"] = "note"
        (self.folder / "notes.json").write_bytes(encode(objects))
        self.assertIn("translate_variables", self.cli("check", status=1))

    def test_chinese_style_is_local_to_the_translated_string(self):
        objs = [
            {"type": "snippet", "category": "<story>", "text": ["Pause...", "Still here"]},
            {
                "type": "ITEM",
                "id": "fruit",
                "name": {"str": "fruit", "//~": "Food"},
                "description": "Eat fruit",
            },
        ]
        (self.folder / "words.json").write_bytes(encode(objs))
        rows = [
            row("fruit", "水果", stage=3),
            row("Eat fruit", "“水果”", stage=3),
            row("Pause...", "等等...", stage=3),
        ]
        self.snapshot.write_bytes(encode(rows))
        self.cli("build")
        snip, item = json.loads(self.package()["mods/测试 Mod/words.json"])
        self.assertEqual(snip["text"][1], "Still here")
        self.assertEqual(snip["text"][0]["text"]["str"], "等等...")
        self.assertEqual(item["name"], {"str_sp": "水果", "//~": "Food"})
        self.assertEqual(item["description"]["str"], "“水果”")
        self.assertIn("//NOLINT(cata-text-style)", item["description"])
        self.assertEqual(item["id"], "fruit")

    def test_ctxt_and_repeated_strings(self):
        objs = [
            {"type": "ITEM", "id": scope, "name": {"str": "blue", "ctxt": scope}}
            for scope in ["mood", "color"]
        ]
        objs.append({"type": "ITEM", "id": "x", "name": "x", "description": "x", "symbol": "x"})
        (self.folder / "words.json").write_bytes(encode(objs))
        rows = [
            row("blue", t, key=term_key(Term("blue", s)), stage=3)
            for s, t in [("color", "蓝色"), ("mood", "低落")]
        ]
        rows += [row("x", "字", stage=1), row("blue", "不应该使用", stage=5)]
        self.snapshot.write_bytes(encode(rows))
        self.cli("build")
        blue, color, x = json.loads(self.package()["mods/测试 Mod/words.json"])
        self.assertEqual(blue["name"], {"str_sp": "低落", "ctxt": "mood"})
        self.assertEqual(color["name"], {"str_sp": "蓝色", "ctxt": "color"})
        self.assertEqual(
            (x["id"], x["name"], x["symbol"], x["description"]), ("x", {"str_sp": "字"}, "x", "字")
        )
        self.assertEqual(len(match(scan(self.folder), {}).mod.terms[Term("x")]), 2)

    def test_legacy_newlines_require_matching_hash_and_context(self):
        source = "日文\nEnglish"
        original = source.replace("\n", r"\n")
        legacy = "位于 /Kenan-Structured-Modpack/测试 Mod/items.json"
        (self.folder / "lines.json").write_bytes(
            encode([{"type": "ITEM", "id": "L", "name": source, "description": "details"}])
        )
        key = term_key(Term(source))
        snapshot = [
            {**row(original, r"译文\n第二行", key=key, stage=5), "context": legacy},
            {**row("details", r"说明\n附注", stage=3), "context": legacy},
            row("Welcome", r"C:\new", stage=3),
        ]
        self.snapshot.write_bytes(encode(snapshot))
        self.cli("build")
        package = self.package()
        item = json.loads(package["mods/测试 Mod/lines.json"])[0]
        self.assertEqual(
            (item["name"], item["description"]), ({"str_sp": "译文\n第二行"}, "说明\n附注")
        )
        self.assertEqual(
            json.loads(package["mods/测试 Mod/modinfo.json"])[0]["description"], r"C:\new"
        )
        self.assertEqual(self.snapshot.read_bytes(), encode(snapshot))
        snapshot[0]["original"] = r"Other\nEnglish"
        self.snapshot.write_bytes(encode(snapshot))
        self.assertIn("冲突", self.cli("check", status=1))

    def test_manual_import_check_does_not_build_or_replace_a_package(self):
        original = self.snapshot.read_bytes()
        self.cli("build")
        package = self.package()
        report = self.data("dist/report.json")
        self.cli("pending")
        drafts = self.data("dist/pending/测试 Mod.json")
        self.assertEqual([r["original"] for r in drafts], ["Welcome"])
        drafts[0]["translation"] = "欢迎"
        drafts.extend([row("old", "  "), row("acorn", "", key="old-key")])
        path = self.root / "dist/pending/测试 Mod.json"
        path.write_bytes(encode(drafts))
        self.cli("check", "--drafts", "dist/pending")
        new = self.data("dist/import/测试 Mod.json")
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0]["stage"], 1)
        self.assertNotIn("current", new[0])
        self.assertEqual(self.package(), package)
        self.assertEqual(self.data("dist/report.json"), report)
        self.assertEqual(self.data("dist/import-report.json")["mods"]["测试 Mod"]["translated"], 3)
        self.assertFalse((self.root / "dist/preview").exists())
        with self.assertRaises(SystemExit) as exc:
            self.cli("build", "--drafts", "dist/pending")
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(original, self.snapshot.read_bytes())
        drafts[0]["key"] = "old-key"
        drafts[0]["original"] = "acorn"
        path.write_bytes(encode(drafts))
        self.cli("check", "--drafts", "dist/pending", status=1)

    def test_nonempty_stage_zero_is_used_and_remains_pending_for_review(self):
        rows = [row("Test Mod", "测试模组"), row("Welcome", "  "), row("acorn", "橡子")]
        self.snapshot.write_bytes(encode(rows))
        self.cli("build")
        files = self.package()
        meta = json.loads(files["mods/测试 Mod/modinfo.json"])[0]
        self.assertEqual((meta["name"], meta["description"]), ("测试模组", "Welcome"))
        self.assertEqual(
            json.loads(files["mods/测试 Mod/items.json"])[0]["name"], {"str_sp": "橡子"}
        )
        report = self.data("dist/report.json")["mods"]["测试 Mod"]
        self.assertEqual(report["translated"], 2)
        self.assertEqual(report["untranslated"], [rows[1]["key"]])
        self.assertEqual(self.snapshot.read_bytes(), encode(rows))
        self.assertEqual(
            self.package("dist/translations.zip")["translations/测试 Mod.json"], encode(rows)
        )
        self.cli("pending")
        pending = self.data("dist/pending/测试 Mod.json")
        self.assertEqual(
            {r["key"]: r["current"] for r in pending}, {r["key"]: r["translation"] for r in rows}
        )
        self.assertTrue(all(r["stage"] == 0 and not r["translation"] for r in pending))

    def test_stage_and_unchanged_data(self):
        self.snapshot.write_bytes(
            encode(
                [
                    row("acorn", "隐藏", stage=-1),
                    row("acorns", "争议", stage=2),
                    row("Welcome", "锁定", stage=9),
                ]
            )
        )
        self.cli("build")
        files = self.package()
        self.assertEqual(
            files["mods/测试 Mod/items.json"], (self.folder / "items.json").read_bytes()
        )
        self.assertEqual(json.loads(files["mods/测试 Mod/modinfo.json"])[0]["description"], "锁定")
        self.assertEqual(self.data("dist/report.json")["mods"]["测试 Mod"]["hidden"], 1)

    def test_format_failure_blocks_publish(self):
        self.assertFalse(validate("%1$s %2$d %%", "%2$d %1$s %%"))
        self.assertFalse(validate("%s: 100%%", "100%% 的%s"))
        self.assertTrue(validate("%s: 100%%", "100% 的%s"))
        self.assertTrue(validate("%s %d", "%d %s"))
        self.assertTrue(validate("<color_red>x</color>", "</color>x<color_red>"))
        self.assertTrue(validate("<u_val:thing>", "<u_val：thing>"))
        for stage in (0, 5):
            with self.subTest(stage=stage):
                self.snapshot.write_bytes(encode([row("Welcome", "欢迎 %s", stage=stage)]))
                self.cli("build", status=1)
                self.assertFalse((self.root / "dist/CNK-R-Modpack.zip").exists())
                self.assertTrue(self.data("dist/report.json")["mods"]["测试 Mod"]["errors"])

    def test_bad_inputs(self):
        self.snapshot.write_bytes(b"bad")
        self.cli("build", status=1)
        self.assertEqual(self.snapshot.read_bytes(), b"bad")
        self.snapshot.write_bytes(encode([row("A"), row("A")]))
        self.cli("check", status=1)
        (self.folder / "bad.json").write_bytes(b'{"id":"a","id":"b"}')
        self.assertIn("JSON 键重复", self.cli("extract", status=1))

    def test_game_checks_an_isolated_copy(self):
        script = self.root / "game stub.exe"
        script.write_bytes(b"stub")

        def fake_run(command, **options):
            self.assertTrue(Path(command[0]).samefile(script))
            self.assertEqual(command[1], "--userdir")
            self.assertEqual(command[3:], ["--check-mods", "测试 Mod"])
            self.assertTrue(Path(options["cwd"]).samefile(script.parent))
            copy = Path(command[2]) / "mods/测试 Mod/items.json"
            self.assertNotEqual(copy, self.folder / "items.json")
            self.assertIn("橡子", copy.read_text(encoding="utf-8-sig"))
            return CompletedProcess(command, 1)

        with (
            patch("modzh.cli.source_link", return_value=""),
            patch("modzh.game.subprocess.run", side_effect=fake_run) as run,
        ):
            self.cli("build", "--game", str(script), status=1)
        run.assert_called_once()
        self.assertFalse((self.root / "dist/CNK-R-Modpack.zip").exists())

    def test_cannot_write_through_output_link(self):
        (self.root / "dist").mkdir()
        try:
            (self.root / "dist/extract").symlink_to(
                self.root / "translations", target_is_directory=True
            )
        except OSError:
            self.skipTest("当前 Windows 用户不能创建符号链接")
        old = self.snapshot.read_bytes()
        self.cli("extract", status=1)
        self.assertEqual(old, self.snapshot.read_bytes())

    def test_key_collision_and_invalid_version(self):
        self.cli("build", "--version", "wrong", status=1)
        self.snapshot.write_bytes(encode([row("Other", key=term_key(Term("acorn")))]))
        self.assertIn("冲突", self.cli("build", status=1))
        self.assertFalse((self.root / "dist/CNK-R-Modpack.zip").exists())
