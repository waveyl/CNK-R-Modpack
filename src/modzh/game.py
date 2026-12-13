"""Headless checks with disposable CDDA user directories."""

import os
import re
import subprocess
import tempfile
from graphlib import CycleError, TopologicalSorter
from pathlib import Path, PurePosixPath

from .files import Error, decode, ensure_plain, mod_dirs, source_files

_BAD_LOAD = re.compile(
    r"Error loading data|Unknown mod:|Missing dependencies:|\bERROR\s*:|"
    r"The program has crashed|Segmentation fault|Assertion .* failed",
    re.IGNORECASE,
)


def metadata(files):
    """Resolve dependencies from the actual package, independent of folder names."""
    result = {}
    for name, data in files.items():
        if PurePosixPath(name).name.lower() != "modinfo.json":
            continue
        document = decode(data, name)
        for entry in document if isinstance(document, list) else [document]:
            if entry.get("type") != "MOD_INFO":
                continue
            ident = entry.get("id", entry.get("ident"))
            deps = entry.get("dependencies", [])
            if not isinstance(ident, str) or not ident or ident in result:
                raise Error(f"{name} 的 MOD_INFO id 缺失或重复")
            if not isinstance(deps, list) or not all(isinstance(d, str) and d for d in deps):
                raise Error(f"{name} 的 dependencies 无效")
            result[ident] = deps
    return result


def load_order(files):
    graph = metadata(files)
    if not graph:
        raise Error("找不到要检查的 MOD_INFO")
    try:
        return [name for name in TopologicalSorter(graph).static_order() if name != "dda"]
    except CycleError as exc:
        raise Error(f"Mod 循环依赖 {exc.args[1]}") from exc


def with_dependencies(root, files):
    """Stage sibling dependencies for --mod checks without adding them to the ZIP."""
    available = {}
    for folder in mod_dirs(root, None):
        info = folder / "modinfo.json"
        ensure_plain(info)
        if info.is_file():
            for ident in metadata({info.name: info.read_bytes()}):
                available[ident] = folder
    staged = dict(files)
    while True:
        needed = set(load_order(staged)) - metadata(staged).keys()
        selected = [available.pop(key) for key in sorted(needed) if key in available]
        if not selected:
            return staged
        for folder in selected:
            for name, path in source_files(folder):
                staged[f"mods/{folder.name}/{name}"] = path.read_bytes()


def stage(user: Path, files: dict[str, bytes], *, quick=False):
    for name in ("config", "save", "cache", "mods"):
        (user / name).mkdir(parents=True, exist_ok=True)
    (user / "config/options.json").write_text(
        '[{"name":"USE_LANG","value":"en"}]\n', encoding="utf-8"
    )
    for name, data in files.items():
        parts = PurePosixPath(name).parts
        if not parts or parts[0] != "mods" or ".." in parts or "\\" in name or ":" in name:
            raise Error(f"无效的 Mod 路径 {name!r}")
        # game::check_mod_data recursively loads ALL interaction overlays, even
        # for absent mods. The world loader (cata_test) handles these itself.
        if quick and "mod_interactions" in parts:
            continue
        dest = user.joinpath(*parts)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)


def check_game(executable: Path, files: dict[str, bytes], ids: list[str], logs: Path | None = None):
    """The game can report an error on stderr and still exit with status 0."""
    game = executable.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="modzh-") as temp:
        user = Path(temp)
        stage(user, files, quick=True)
        for index, ident in enumerate(ids):
            log = user / "config/debug.log"
            log.unlink(missing_ok=True)
            print(f"检查 CDDA 数据 [{ident}]", flush=True)
            result = subprocess.run(
                [str(game), "--userdir", temp + os.sep, "--check-mods", ident],
                cwd=game.parent,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=300,
                check=False,
            )
            console = (result.stdout or b"").decode("utf-8", "replace")
            diagnostic = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
            output = console + "\n" + diagnostic
            if logs:
                logs.mkdir(exist_ok=True, parents=True)
                (logs / f"load-{index:02}.log").write_text(output, encoding="utf-8")
            message = _BAD_LOAD.search(output)
            if result.returncode or message or f"[{ident}]" not in console or not diagnostic:
                reason = output[message.start() :] if message else output
                raise Error(
                    f"CDDA [{ident}] 加载检查失败，退出码 {result.returncode}\n{reason[:1800]}"
                )
