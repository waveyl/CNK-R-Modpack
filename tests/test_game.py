import json
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from ci.compatibility import cases, package, run_world
from ci.experimental import resolve
from modzh.build import build
from modzh.catalog import load_rows, match
from modzh.extract import scan
from modzh.files import Error, encode
from modzh.game import check_game, load_order, stage, with_dependencies
from tests.shared import fixture, row


def info(ident, *deps):
    return encode([{"type": "MOD_INFO", "id": ident, "dependencies": list(deps)}])


class GameTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.executable = self.root / "cata"
        self.executable.touch()
        self.files = {
            "mods/first/modinfo.json": info("addon", "parent"),
            "mods/first/mod_interactions/optional/data.json": b"[]",
            "mods/last/modinfo.json": info("parent", "dda", "optional"),
        }

    def test_chinese_package_includes_stage_zero_but_skips_disputed_and_hidden_rows(self):
        folder = fixture(self.root, "sample")
        snapshot = self.root / "translations/sample.json"
        before = encode(
            [
                row("Test Mod", "测试模组", stage=0),
                row("Welcome", "有疑问", stage=2),
                row("acorn", "已隐藏", stage=-1),
            ]
        )
        snapshot.write_bytes(before)
        catalog = match(scan(folder), load_rows(snapshot))
        build(self.root, [catalog], pack=True, version="2026-12-21-1602")
        chinese = package(self.root, "chinese")
        original = package(self.root, "original")
        meta = json.loads(chinese["mods/sample/modinfo.json"])[0]
        self.assertEqual((meta["name"], meta["description"]), ("测试模组", "Welcome"))
        self.assertEqual(json.loads(original["mods/sample/modinfo.json"])[0]["name"], "Test Mod")
        item = "mods/sample/items.json"
        self.assertEqual(chinese[item], original[item])
        self.assertEqual(snapshot.read_bytes(), before)
        with self.assertRaises(Error):
            package(self.root, "preview")

    def test_graph_and_world_order(self):
        plans = list(cases(self.files))
        self.assertEqual(len(plans), 3)
        self.assertEqual(plans[0][1], ["dda", "optional", "parent"])
        self.assertEqual(plans[1][1], ["dda", "optional", "parent", "addon"])
        self.assertEqual(plans[-1][1], plans[1][1])
        self.assertIn("default_overmap_generation_always_succeeds", plans[-1][2])
        self.files["mods/z/modinfo.json"] = info("optional", "addon")
        with self.assertRaisesRegex(Error, "循环"):
            load_order(self.files)

    def test_quick_world_only_includes_requested_mod_and_dependencies(self):
        self.files["mods/else/modinfo.json"] = info("unrelated", "dda")
        plans = list(cases(self.files, "addon"))
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0][1], ["dda", "optional", "parent", "addon"])
        self.assertIn("cnkr_loaded_mods", plans[0][2])
        self.assertNotIn("default_overmap_generation_always_succeeds", plans[0][2])
        with self.assertRaisesRegex(Error, "找不到"):
            list(cases(self.files, "missing"))

    def test_selected_mod_can_use_its_sibling_without_packaging_it(self):
        folder = fixture(self.root, "parent")
        original = {"mods/selected/modinfo.json": info("selected", "parent")}
        combined = with_dependencies(self.root, original)
        self.assertEqual(len(original), 1)
        self.assertEqual(combined["mods/parent/items.json"], (folder / "items.json").read_bytes())

    def test_data_loading_matches_the_world_loader(self):
        stage(self.root / "world", self.files)
        stage(self.root / "quick", self.files, quick=True)
        overlay = "mods/first/mod_interactions/optional/data.json"
        self.assertTrue((self.root / "world" / overlay).is_file())
        self.assertFalse((self.root / "quick" / overlay).exists())
        self.assertTrue((self.root / "quick/mods/first/modinfo.json").is_file())
        with self.assertRaises(Error):
            stage(self.root / "world", {"mods/../../oops": b"bad"})

    def test_zero_exit_does_not_hide_engine_failures(self):
        for console, log in (
            ("Checking mod [addon]\nError loading data: bad JSON", "OK"),
            ("Checking mod [addon]", "file.cpp: ERROR : failure"),
            ("Checking mod [other]", "OK"),
            ("Checking mod [addon]", ""),
        ):

            def failed(cmd, console=console, log=log, **kwargs):
                if log:
                    (Path(cmd[2]) / "config/debug.log").write_text(log, encoding="utf-8")
                return CompletedProcess(cmd, 0, console.encode())

            with (
                self.subTest(console=console, log=log),
                patch("modzh.game.subprocess.run", side_effect=failed),
                self.assertRaisesRegex(Error, "加载检查失败"),
            ):
                check_game(self.executable, self.files, ["addon"])

    def test_quick_verifies_every_id(self):
        def run(cmd, **kwargs):
            user = Path(cmd[2])
            self.assertTrue((user / "mods/first/modinfo.json").exists())
            self.assertEqual(
                json.loads((user / "config/options.json").read_bytes())[0]["value"], "en"
            )
            self.assertFalse((user / "config/debug.log").exists())
            (user / "config/debug.log").write_text("ok", encoding="utf-8")
            return CompletedProcess(cmd, 0, f"Checking mod [{cmd[-1]}]".encode())

        with patch("modzh.game.subprocess.run", side_effect=run) as game:
            check_game(self.executable, self.files, ["parent", "addon"])
        self.assertEqual(game.call_count, 2)
        self.assertFalse(Path(game.call_args.args[0][2]).exists())

    def test_world_must_run_the_named_cases(self):
        def fake(cmd, **kwargs):
            out = Path(cmd[cmd.index("--out") + 1])
            out.write_text(
                '<testsuites><testsuite><testcase name="force_load_game"/></testsuite></testsuites>',
                encoding="utf-8",
            )
            kwargs["stdout"].write(b"Game data loaded\n")
            return CompletedProcess(cmd, 0)

        with (
            patch("ci.compatibility.subprocess.run", side_effect=fake),
            self.assertRaisesRegex(Error, "cnkr_missing"),
        ):
            run_world(
                self.root,
                self.files,
                ["dda", "parent"],
                ["force_load_game", "cnkr_missing"],
                self.root / "case",
            )

    def test_only_staged_mod_typography_can_explain_an_initialization_failure(self):
        header = (
            "01:02:03.456 ERROR : src/text_style_check_reader.cpp:63 [get_next] (json-error)\n"
            "Json error: file {path}, at line 1,002, character 8:\n"
        )
        spacing = (
            "insufficient spaces at this location.  2 required, but only 1 found.\n"
            '    Suggested fix: insert " "\n'
        )
        punctuation = (
            "\x1b[0m\x1b[0;36mellipsis preferred over three dots.\n"
            '    Suggested fix: replace "..." with "…"\n'
        )
        loaded = "01:02:04.000 INFO : Game data loaded\n"
        reason = (
            "01:02:05.000 INFO : Treating result as failure due to error logged during "
            "initialization.\n"
        )
        clean = (
            '<testsuites><testsuite errors="0" failures="0">'
            '<testcase name="cnkr_loaded_mods" status="run"/></testsuite></testsuites>'
        )
        style = header + spacing

        def check(log, code=1, xml=clean, path=None):
            def fake(cmd, **kwargs):
                user = Path(cmd[1].removeprefix("--user-dir=")).as_posix().lstrip("/")
                file = path or f"{user}/mods/first/modinfo.json"
                Path(cmd[cmd.index("--out") + 1]).write_text(xml, encoding="utf-8")
                kwargs["stdout"].write(log.format(path=file).encode())
                return CompletedProcess(cmd, code)

            with (
                patch("ci.compatibility.subprocess.run", side_effect=fake),
                patch("builtins.print"),
            ):
                return run_world(
                    self.root,
                    self.files,
                    ["dda", "addon"],
                    ["cnkr_loaded_mods"],
                    self.root / "case",
                )

        self.assertEqual(check(loaded, code=0), 0)
        self.assertEqual(check(style + loaded, code=0), 1)
        self.assertEqual(check(style + header + punctuation + loaded + reason), 2)
        self.assertIn("Suggested fix", (self.root / "case.log").read_text(encoding="utf-8"))
        valid = style + loaded + reason
        runtime_error = clean.replace(
            "</testsuite>", "<system-err>ERROR : invalid aspect</system-err></testsuite>"
        )
        for bad, options in (
            (valid, {"path": "data/mods/dda/core.json"}),
            (valid, {"path": "another/user/mods/first/modinfo.json"}),
            (valid.replace("text_style_check_reader", "translation"), {}),
            (
                valid.replace(
                    spacing.splitlines()[0], "ANYTHING preferred over replacement character."
                ),
                {},
            ),
            (valid.replace(spacing.splitlines()[0], "unknown diagnostic."), {}),
            (valid.replace("Suggested fix", "No fix"), {}),
            (valid.replace(loaded, loaded + "Test world left for inspection.\n"), {}),
            (style + "ERROR : invalid id\n" + loaded + reason, {}),
            (style + loaded + "ERROR : invalid id\n" + reason, {"code": 0}),
            (loaded + style + reason, {}),
            (style + reason, {}),
            (style + loaded, {}),
            (loaded + reason, {}),
            (valid, {"code": -11}),
            (valid, {"code": 2}),
            (valid, {"xml": clean.replace('errors="0"', 'errors="1"')}),
            (valid, {"xml": runtime_error}),
            (loaded, {"code": 0, "xml": runtime_error}),
            (loaded, {"code": 0, "xml": ""}),
            (valid, {"xml": clean.replace('status="run"/>', 'status="run"><failure/></testcase>')}),
            (valid, {"xml": clean.replace('status="run"/>', 'status="run"><skipped/></testcase>')}),
            (valid, {"xml": clean.replace("cnkr_loaded_mods", "other")}),
        ):
            with self.subTest(log=bad, options=options), self.assertRaises(Error):
                check(bad, **options)


class ExperimentalTest(unittest.TestCase):
    def test_only_released_tags_with_an_engine_build_are_selected(self):
        def release(number, draft=False, ready=True):
            return {
                "tag_name": "cdda-experimental-2026-12-12-" + number,
                "published_at": "2026-12-12",
                "draft": draft,
                "assets": [{"name": "cdda-linux-terminal-only-x64-build.tar.gz"}] if ready else [],
            }

        def request(path):
            if path == "releases?per_page=30":
                return [
                    release("2000", draft=True),
                    release("1910"),
                    release("1920"),
                    release("1950", ready=False),
                ]
            if path.endswith("1920"):
                return {"object": {"type": "tag", "sha": "a" * 40}}
            return {"object": {"type": "commit", "sha": "b" * 40}}

        result = resolve("", request)
        self.assertEqual(result["commit"], "b" * 40)
        self.assertEqual(result["version"], "2026-12-12-1920")
        with self.assertRaises(ValueError):
            resolve("master", request)
        with self.assertRaises(ValueError):
            resolve("2026-12-12-1910", lambda path: release("1920"))
