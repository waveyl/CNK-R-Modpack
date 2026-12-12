import hashlib
import json
import os
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from modzh.cli import main
from modzh.files import encode


def row(text, translation="", *, key=None, stage=0):
    return {
        "original": text,
        "translation": translation,
        "stage": stage,
        "key": key or hashlib.md5(text.encode(), usedforsecurity=False).hexdigest(),
    }


def fixture(root, name="测试 Mod"):
    folder = root / "mods" / name
    folder.mkdir(parents=True)
    (folder / "modinfo.json").write_bytes(
        encode([{"type": "MOD_INFO", "id": name, "name": "Test Mod", "description": "Welcome"}])
    )
    (folder / "items.json").write_bytes(
        b'\xef\xbb\xbf[ { "type": "ITEM", "id": "acorn", "name": { "str": "acorn", '
        b'"str_pl": "acorns" }, "price": 1.00, "flags": ["acorn"] } ]\r\n'
    )
    (folder / "贴图.png").write_bytes(bytes(range(256)))
    (root / "translations").mkdir(exist_ok=True)
    (root / "translations" / f"{name}.json").write_bytes(
        encode(
            [
                row("acorn", "橡子", key="old-key", stage=5),
                row("acorns", "橡子", stage=3),
                row("Test Mod", "测试模组", stage=1),
            ]
        )
    )
    return folder


class Workspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.root)
        self.folder = fixture(self.root)
        self.snapshot = self.root / "translations/测试 Mod.json"

    def cli(self, *args, status=0):
        stream = StringIO()
        with redirect_stderr(stream), redirect_stdout(stream):
            result = main(list(args))
        self.assertEqual(result, status, stream.getvalue())
        return stream.getvalue()

    def data(self, name):
        return json.loads((self.root / name).read_bytes())

    def package(self, path="dist/CNK-R-Modpack.zip"):
        with zipfile.ZipFile(path) as pack:
            return {name: pack.read(name) for name in pack.namelist()}
