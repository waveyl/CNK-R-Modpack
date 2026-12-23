import json

from modzh.catalog import match, term_key
from modzh.extract import Term, scan
from modzh.files import encode
from tests.shared import Workspace, row


class Plurals(Workspace):
    def test_one_key_both_locations_and_legacy_review(self):
        singular = row("acorn", "橡子", key="old-key", stage=5)
        plural = row("acorns", "橡实", key="old-plural", stage=9)
        snapshot = encode([singular, plural])
        self.snapshot.write_bytes(snapshot)
        self.cli("extract")
        rows = self.data("dist/extract/测试 Mod.json")
        self.assertEqual({r["original"] for r in rows}, {"Test Mod", "Welcome", "acorn"})
        item = next(r for r in rows if r["original"] == "acorn")
        self.assertEqual({k: item[k] for k in singular}, singular)
        self.assertIn("复数原文 · acorns", item["context"])
        locations = self.data("dist/locations/测试 Mod.json")
        self.assertEqual(
            locations["fields"]["old-key"], ["items.json#/0/name/str", "items.json#/0/name/str_pl"]
        )
        self.assertEqual(locations["obsolete"], ["old-plural"])
        self.assertEqual(
            locations["plural_reviews"],
            [{"singular": singular, "plural": plural, "location": "items.json#/0/name/str_pl"}],
        )
        self.cli("build")
        self.assertEqual(
            json.loads(self.package()["mods/测试 Mod/items.json"])[0]["name"], {"str_sp": "橡子"}
        )
        report = self.data("dist/report.json")["mods"]["测试 Mod"]
        self.assertEqual(report["plural_reviews"], locations["plural_reviews"])
        self.assertEqual(self.snapshot.read_bytes(), snapshot)

    def test_only_plural_translated_is_not_silently_imported(self):
        self.snapshot.write_bytes(encode([row("acorns", "橡子", stage=5)]))
        self.cli("build")
        self.assertEqual(
            self.package()["mods/测试 Mod/items.json"], (self.folder / "items.json").read_bytes()
        )
        self.assertEqual(
            len(self.data("dist/report.json")["mods"]["测试 Mod"]["plural_reviews"]), 1
        )
        self.cli("pending")
        path = self.root / "dist/pending/测试 Mod.json"
        drafts = self.data(path)
        self.assertEqual([r["original"] for r in drafts], ["Test Mod", "Welcome", "acorn"])
        draft = drafts[-1]
        self.assertEqual(draft["current"], "")
        draft["translation"] = "橡子"
        path.write_bytes(encode([draft]))
        self.cli("check", "--drafts", "dist/pending")
        imports = self.data("dist/import/测试 Mod.json")
        self.assertEqual([r["original"] for r in imports], ["acorn"])
        report = self.data("dist/import-report.json")["mods"]["测试 Mod"]
        self.assertFalse(report["plural_reviews"])
        self.snapshot.write_bytes(encode([row("acorn", "橡子"), row("acorns", "橡子", stage=5)]))
        self.cli("build")
        item = json.loads(self.package()["mods/测试 Mod/items.json"])[0]
        self.assertEqual(item["name"], {"str_sp": "橡子"})
        self.assertFalse(self.data("dist/report.json")["mods"]["测试 Mod"]["plural_reviews"])

    def test_untranslated_or_intentionally_english_retains_both_forms(self):
        for stage, text in ((-1, "旧译"), (0, ""), (0, "acorn"), (2, "旧译"), (3, "acorn")):
            with self.subTest(stage=stage):
                singular = row("acorn", text, stage=stage)
                self.snapshot.write_bytes(encode([singular, row("acorns", "acorns", stage=3)]))
                self.cli("build")
                self.assertEqual(
                    self.package()["mods/测试 Mod/items.json"],
                    (self.folder / "items.json").read_bytes(),
                )
                self.assertFalse(
                    self.data("dist/report.json")["mods"]["测试 Mod"]["plural_reviews"]
                )

    def test_scope_metadata_and_independent_use_of_plural_text(self):
        data = [
            {
                "type": "ITEM",
                "id": "mice",
                "name": {"str": "mouse", "str_pl": "mice", "ctxt": "animal", "//~": "rodent"},
                "description": "mice",
                "variants": [{"name": {"str": "mouse", "str_pl": "mouses", "ctxt": "device"}}],
            },
            {"type": "ITEM", "id": "plural", "name": {"str": "mice", "str_pl": "mice"}},
        ]
        (self.folder / "words.json").write_bytes(encode(data))
        rows = [
            row("mouse", "老鼠", key=term_key(Term("mouse", "animal")), stage=5),
            row("mouse", "鼠标", key=term_key(Term("mouse", "device")), stage=3),
            row("mice", "鼠群", stage=3),
        ]
        self.snapshot.write_bytes(encode(rows))
        self.cli("build")
        obj, other = json.loads(self.package()["mods/测试 Mod/words.json"])
        self.assertEqual(obj["id"], "mice")
        self.assertEqual(obj["name"], {"str_sp": "老鼠", "ctxt": "animal", "//~": "rodent"})
        self.assertEqual(obj["variants"][0]["name"], {"str_sp": "鼠标", "ctxt": "device"})
        self.assertEqual(obj["description"], "鼠群")
        self.assertEqual(other["name"], {"str_sp": "鼠群"})
        report = self.data("dist/report.json")["mods"]["测试 Mod"]
        self.assertFalse(report["plural_reviews"])
        self.assertFalse(report["obsolete"])

    def test_shared_single_character_keeps_its_own_context(self):
        names = [{"str": "X", "str_pl": "Xs", "ctxt": s} for s in ("letter", "mark")]
        item = {"type": "ITEM", "name": names[0], "variants": [{"name": names[1]}]}
        (self.folder / "words.json").write_bytes(encode(item))
        mod = scan(self.folder)
        for scope, prefix in [("letter", ()), ("mark", ("variants", 0))]:
            term = Term("X", scope)
            self.assertEqual(
                [h.path for h in mod.terms[term]], [(*prefix, "name", k) for k in ("str", "str_pl")]
            )

    def test_all_explicit_forms_are_visible_and_checked(self):
        names = ["leafs", "leaves", "leafs", "leaves", "leafs", "%d leaves"]
        (self.folder / "words.json").write_bytes(
            encode([{"type": "ITEM", "name": {"str": "leaf", "str_pl": p}} for p in names])
        )
        catalog = match(scan(self.folder), {})
        context = catalog.rows[term_key(Term("leaf"))]["context"]
        for plural in set(names):
            self.assertEqual(context.count(f"复数原文 · {plural}\n"), 1)
        self.snapshot.write_bytes(encode([row("leaf", "叶子", stage=3)]))
        self.cli("build", status=1)
        error = self.data("dist/report.json")["mods"]["测试 Mod"]["errors"][0]
        self.assertEqual(error["location"], "words.json#/5/name/str_pl")
        self.assertIn("%d leaves", error["issues"][0])
        self.assertIn("占位符", error["issues"][0])
        self.assertFalse((self.root / "dist/CNK-R-Modpack.zip").exists())
