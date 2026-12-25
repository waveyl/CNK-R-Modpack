import json
import os
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from ci.compatibility import refresh_lights
from modzh import smiler_lights as lights
from modzh.build import build
from modzh.catalog import match
from modzh.extract import scan
from modzh.files import Error, encode


def item(name, parent=None, **fields):
    obj = {"type": "ITEM", "id": name, **fields}
    if parent:
        obj["copy-from"] = parent
    return obj


def lamp(name, light, uv=False):
    flags = ["SPAWN_ACTIVE"] + (["UV_LIGHT"] if uv else [])
    return [
        item(name, use_action={"type": "transform", "target": name + "_on"}),
        item(name + "_on", name, flags=flags, light=light, revert_to=name),
    ]


class SmilerLightsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "data"
        self.core = self.data / "json" / "tools.json"
        self.core.parent.mkdir(parents=True)
        self.add_mod(self.data / "mods" / "Backrooms", "backrooms")
        self.mod = self.root / "mods" / lights.DIRECTORY
        self.add_mod(self.mod, lights.MOD)
        self.uv = self.mod / "uv.json"
        self.uv.write_bytes(encode(lamp("br_uv_torch", 250, True)))
        self.items = [
            *lamp("flashlight", 300),
            item("lamp_on", light=700),
            item("glow_lit", light=900),
            item("candle", light=8),
        ]
        self.core.write_bytes(encode(self.items))
        self.target = self.root / lights.SOURCE

    def add_mod(self, folder, name, objects=(), deps=("dda",)):
        folder.mkdir(parents=True)
        (folder / "modinfo.json").write_bytes(
            encode([{"type": "MOD_INFO", "id": name, "dependencies": deps}])
        )
        (folder / "objects.json").write_bytes(encode(objects))

    def refresh(self):
        return lights.refresh(self.root, self.data, write=True)[1]

    def sources(self):
        return json.loads(self.target.read_bytes())[0]["//"]["sources"]

    def test_inheritance_threshold_and_stable_refresh(self):
        self.items.extend(
            [
                {"type": "ITEM", "abstract": "bright", "light": 450},
                item(["a", "b"], "bright"),
                item("dim", "bright", relative={"light": -151}),
                item("c", "dim", proportional={"light": 2}),
                item("off", "a", light=0),
            ]
        )
        self.core.write_bytes(encode(self.items))
        self.assertEqual(len(self.refresh()), 6)
        table = self.sources()
        self.assertEqual(table["dda/b"], 450)
        self.assertEqual(table["dda/c"], 598)
        self.assertNotIn("dda/bright", table)
        self.assertNotIn("dda/dim", table)
        self.assertNotIn("dda/off", table)
        self.assertNotIn(lights.MOD + "/" + lights.UV, table)
        initial = self.target.read_bytes()
        self.core.write_bytes(encode(self.items[::-1]))
        self.assertEqual(self.refresh(), [])
        self.assertEqual(initial, self.target.read_bytes())
        self.items[1]["light"] = 460
        self.items.append(item("brighter", light=800))
        self.core.write_bytes(encode(self.items))
        self.assertTrue(self.refresh())
        self.assertNotIn("dda/a", self.sources())

    def test_conditional_items_and_same_id_overrides(self):
        self.add_mod(
            self.data / "mods" / "one",
            "mod_1",
            [item("magic_light", light=300), item("lamp_on", "lamp_on", light=10)],
        )
        self.add_mod(self.data / "mods" / "two", "mod_2", [item("magic_light", light=8)])
        self.add_mod(
            self.root / "mods" / "child",
            "child",
            [item("inherited", "magic_light")],
            deps=["mod_1"],
        )
        overlay = self.mod / "mod_interactions" / "mod_1"
        overlay.mkdir(parents=True)
        (overlay / "extra.json").write_bytes(encode([item("extra", "magic_light")]))
        self.refresh()
        self.assertEqual(self.sources()["child/inherited"], 300)
        world, equipped = json.loads(self.target.read_bytes())
        ground = world["effect"][1]["then"]
        self.assertEqual(ground["max_radius"], 11)
        self.assertEqual(world["effect"][0]["npc_range"], 11)
        filters = {i: f for f in ground["search_data"] for i in f["id"]}
        checks = filters["magic_light"]["condition"]["and"]
        self.assertIn({"mod_is_loaded": "mod_1"}, checks)
        self.assertIn({"not": {"mod_is_loaded": "mod_2"}}, checks)
        self.assertIn({"mod_is_loaded": "mod_1"}, filters["extra"]["condition"]["and"])
        self.assertIn({"not": {"mod_is_loaded": "mod_1"}}, filters["lamp_on"]["condition"]["and"])
        self.assertEqual(
            filters["flashlight_on"]["condition"], {"math": ["distance('u', 'npc') <= 5"]}
        )
        carried = equipped["effect"][0]["search_data"]
        self.assertTrue(all(f["held_only"] and f["id"] for f in carried))
        self.assertEqual({i for f in carried for i in f["id"]}, set(filters))

    def test_valid_changes_report_additions_removals_and_brightness(self):
        self.refresh()
        self.items[2]["light"] = 650
        self.items[3] = item("new_lamp", light=600)
        self.core.write_bytes(encode(self.items))
        self.assertEqual(
            self.refresh(),
            ["dda/glow_lit 900 → —", "dda/lamp_on 700 → 650", "dda/new_lamp — → 600"],
        )

    def test_invalid_inputs_leave_previous_file_intact(self):
        self.refresh()
        original = self.target.read_bytes()
        wrong = self.items.copy()
        wrong[1] = {**wrong[1], "light": "300"}
        for reason, data in [
            ("tools.json", b"[{"),
            ("light", encode(wrong)),
            ("flashlight_on", encode(self.items[2:])),
            ("lamp_on", encode([*self.items[:2], item("lamp_on", lumens=500), *self.items[3:]])),
            ("copy-from", encode([*self.items, item("orphan", "unknown")])),
            ("循环", encode([*self.items, item("x", "y"), item("y", "x")])),
            ("缩减", encode(self.items[:2])),
        ]:
            with self.subTest(reason=reason):
                self.core.write_bytes(data)
                with self.assertRaisesRegex(Error, reason):
                    self.refresh()
                self.assertEqual(original, self.target.read_bytes())

    def test_uv_flag_and_activation_path_are_guarded(self):
        self.refresh()
        original = self.target.read_bytes()
        uv = lamp("br_uv_torch", 250, True)
        uv[0]["use_action"]["target"] = "renamed"
        self.uv.write_bytes(encode(uv))
        with self.assertRaisesRegex(Error, "br_uv_torch_on"):
            self.refresh()
        self.uv.write_bytes(encode(lamp("br_uv_torch", 250)))
        with self.assertRaisesRegex(Error, "UV_LIGHT"):
            self.refresh()
        self.assertEqual(original, self.target.read_bytes())

    def test_malformed_baseline_is_not_overwritten(self):
        self.refresh()
        self.target.write_bytes(b"[]")
        with self.assertRaisesRegex(Error, "原有"):
            self.refresh()
        self.assertEqual(self.target.read_bytes(), b"[]")

    def test_numeric_edits_follow_game_precedence(self):
        self.items.extend(
            [
                item("direct", "lamp_on", light=350, proportional={"light": 2}),
                item("scaled", "lamp_on", proportional={"light": 0.5}, relative={"light": 100}),
            ]
        )
        self.core.write_bytes(encode(self.items))
        self.refresh()
        self.assertEqual(self.sources()["dda/direct"], 350)
        self.assertEqual(self.sources()["dda/scaled"], 350)

    def test_ci_stages_same_filters_for_checks_and_release_snapshot(self):
        self.refresh()
        baseline = self.target.read_bytes()
        self.core.write_bytes(encode([*self.items, item("new_lamp", light=450)]))
        folder = self.root / "dist/compatibility"
        summary = self.root / "summary.md"
        with (
            patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)),
            redirect_stdout(StringIO()) as log,
        ):
            current = refresh_lights(self.root, self.root, folder)
            self.assertEqual(self.target.read_bytes(), baseline)
            self.assertEqual((folder / self.target.name).read_bytes(), current)
            self.assertIn("dda/new_lamp", summary.read_text(encoding="utf-8"))
            refresh_lights(self.root, self.root, folder, for_release=True)
            self.assertEqual(self.target.read_bytes(), current)
            self.core.write_bytes(b"[{")
            with self.assertRaisesRegex(Error, "tools.json"):
                refresh_lights(self.root, self.root, folder, for_release=True)
            self.assertEqual(self.target.read_bytes(), current)
        self.assertIn("::error::笑魇强光清单生成失败", log.getvalue())
        build(self.root, [match(scan(self.mod), {})], pack=True)
        for name in ("translations.zip", "CNK-R-Modpack.zip"):
            with zipfile.ZipFile(self.root / "dist" / name) as archive:
                self.assertEqual(archive.read(lights.SOURCE), current)
