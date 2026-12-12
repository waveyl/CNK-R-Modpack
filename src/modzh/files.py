"""Filesystem boundaries, strict JSON and atomic output helpers."""

import json
import os
import stat
import tempfile
from pathlib import Path


class Error(Exception):
    """A diagnostic suitable for the CLI."""


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Error(f"JSON 键重复 {key!r}")
        result[key] = value
    return result


def _invalid(value):
    raise Error(f"JSON 数值无效 {value}")


def decode(data: bytes, label) -> object:
    try:
        return json.loads(
            data.decode("utf-8-sig"), object_pairs_hook=_object, parse_constant=_invalid
        )
    except (UnicodeError, ValueError, Error) as exc:
        raise Error(f"{label} — {exc}") from exc


def encode(data) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def ensure_plain(path: Path):
    # Windows junctions are not covered by Path.is_symlink on Python 3.11.
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise Error(f"不能通过链接读取或写入 {path}")


def atomic_write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(data)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def output(root: Path, *parts: str) -> Path:
    dest = root / "dist"
    ensure_plain(dest)
    for part in parts:
        dest /= part
        ensure_plain(dest)
    return dest


def mod_dirs(root: Path, selected: str | None) -> list[Path]:
    mods = root / "mods"
    for directory in (mods, root / "translations", root / "dist"):
        ensure_plain(directory)
    if not mods.is_dir():
        raise Error("未找到 mods/，请在项目根目录运行")
    paths = []
    used = set()
    for child in sorted(mods.iterdir(), key=lambda p: p.name):
        if child.name.startswith("."):
            continue
        ensure_plain(child)
        if not child.is_dir():
            continue
        if any(c in child.name for c in '/\\:*?"<>|\r\n') or child.name.endswith((" ", ".")):
            raise Error(f"Mod 目录名不适用于 Windows {child.name!r}")
        if child.name.casefold() in used:
            raise Error(f"Mod 目录名大小写冲突 {child.name}")
        used.add(child.name.casefold())
        if not selected or selected == child.name:
            paths.append(child)
    if selected and not paths:
        raise Error(f"找不到 Mod 目录 {selected!r}")
    return paths


def source_files(folder: Path):
    def visit(directory):
        names = set()
        for path in sorted(directory.iterdir(), key=lambda p: p.name):
            if path.name.startswith("."):
                continue
            ensure_plain(path)
            normalized = path.name.casefold()
            if normalized in names or any(c in normalized for c in '/\\:*?"<>|\r\n'):
                raise Error(f"不兼容的资源路径 {path}")
            names.add(normalized)
            if path.is_dir():
                yield from visit(path)
            elif path.is_file():
                yield path.relative_to(folder).as_posix(), path

    yield from visit(folder)
