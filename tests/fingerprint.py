"""Emit a digest of a real offline build, even before the first Mod is added."""

import hashlib
import os
import tempfile
from contextlib import chdir, redirect_stdout
from pathlib import Path

from modzh.cli import main
from modzh.files import mod_dirs
from tests.shared import fixture


def fingerprint():
    with open(os.devnull, "w") as silent, redirect_stdout(silent):
        if main(["build", "--version", "2026-12-12-0708"]):
            raise SystemExit(1)
    return " ".join(
        f"{package}={hashlib.sha256(Path('dist', package).read_bytes()).hexdigest()}"
        for package in ("CNK-R-Modpack.zip", "translations.zip")
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp, chdir(temp):
        fixture(Path(temp))
        print("fixture", fingerprint())
    if mod_dirs(Path.cwd(), None):
        print("mods", fingerprint())
