"""Offline builds. Neither the Mod inputs nor the catalogs are ever rewritten."""

import hashlib
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from stream_zip import ZIP_32, ZIP_64, ZipError, ZipOverflowError, stream_zip
from zlib_ng import zlib_ng

from . import CDDA_REVISION, CDDA_TAG
from .catalog import Catalog, load_rows, usable, validate
from .extract import pointer, render
from .files import Error, atomic_write, encode, output
from .game import check_game, with_dependencies

PACKAGE = "CNK-R-Modpack"


def archive(files: dict[str, bytes]) -> bytes:
    # System Python builds may use zlib or zlib-ng. Pin the raw DEFLATE
    # implementation as well as entry order, attributes and timestamps.
    def compressor():
        return zlib_ng.compressobj(level=9, wbits=-15)

    def pack(method):
        entries = (
            (name, datetime(1980, 1, 1), 0o100644, method, (data,))
            for name, data in sorted(files.items())
        )
        return b"".join(stream_zip(entries, get_compressobj=compressor, extended_timestamps=False))

    try:
        try:
            return pack(ZIP_32)
        except ZipOverflowError:
            return pack(ZIP_64)
    except ZipError as exc:
        raise Error(f"ZIP 打包失败 {type(exc).__name__}") from exc


def _localized(catalog: Catalog, drafts: Path | None):
    mod = catalog.mod
    changes = []
    if drafts is not None:
        path = drafts / f"{mod.name}.json"
        changes = catalog.changes(load_rows(path, required=True))
    rows = {**catalog.rows, **{r["key"]: r for r in changes}}
    edits = defaultdict(dict)
    errors = []
    translated = hidden = 0
    missing = []
    for key, row in rows.items():
        if row["stage"] == -1:
            hidden += 1
            continue
        text = row["translation"]
        if not usable(row):
            missing.append(key)
            continue
        term = catalog.terms[key]
        hits = mod.terms[term]
        location = hits[0]
        issues = validate(row["original"], text)
        if not issues and text != row["original"]:
            for plural, hit in mod.plurals.get(term, {}).items():
                issues = [f"复数 {plural!r} — {issue}" for issue in validate(plural, text)]
                if issues:
                    location = hit
                    break
        if issues:
            errors.append(
                {
                    "key": key,
                    "issues": issues,
                    "original": row["original"],
                    "translation": text,
                    "location": f"{location.file}#{pointer(location.path)}",
                }
            )
            continue
        translated += 1
        if text != row["original"]:
            for hit in hits:
                edits[hit.file][hit] = text
    total = len(rows) - hidden
    report = {
        "id": mod.mod_id,
        "total": total,
        "translated": translated,
        "coverage": round(translated / total, 4) if total else 1.0,
        "hidden": hidden,
        "untranslated": missing,
        "obsolete": catalog.obsolete,
        "plural_reviews": catalog.plural_reviews(rows),
        "warnings": mod.warnings,
        "errors": errors,
    }
    files = {
        f"mods/{mod.name}/{name}": render(data, edits.get(name, {}), f"{mod.name}/{name}")
        for name, data in mod.files.items()
    }
    return files, report, changes


def build(
    root: Path,
    catalogs: list[Catalog],
    *,
    pack: bool,
    version: str = "",
    drafts: Path | None = None,
    game: Path | None = None,
    single: bool = False,
):
    if not catalogs and pack:
        raise Error("mods/ 中没有可打包的 Mod")
    if version and not re.fullmatch(r"(?:cdda-experimental-)?\d{4}-\d{2}-\d{2}-\d{4}", version):
        raise Error("实验版号格式应为 YYYY-MM-DD-HHMM，可带 cdda-experimental- 前缀")
    dest = ("preview",) if drafts is not None else ()
    suffix = f"-{catalogs[0].mod.name}" if single else ""
    reports = {}
    files = {}
    snapshots = {}
    imports = {}
    for catalog in catalogs:
        name = catalog.mod.name
        localized, report, changes = _localized(catalog, drafts)
        reports[name] = report
        files.update(localized)
        imports[name] = changes
        snapshot = root / "translations" / f"{name}.json"
        if snapshot.is_file():
            snapshots[f"translations/{name}.json"] = snapshot.read_bytes()
        print(
            f"{name}  {report['translated']}/{report['total']}  "
            f"{report['coverage']:.1%}  单复数待审 {len(report['plural_reviews'])}  "
            f"警告 {len(report['warnings'])}  错误 {len(report['errors'])}"
        )
    count = sum(len(r["errors"]) for r in reports.values())
    report_path = output(root, *dest, f"report{suffix}.json")
    summary = {
        "version": version,
        "extractor": CDDA_TAG,
        "revision": CDDA_REVISION,
        "preview": drafts is not None,
        "mods": reports,
        "snapshots": {p: hashlib.sha256(d).hexdigest() for p, d in sorted(snapshots.items())},
    }
    atomic_write(report_path, encode(summary))
    if count:
        raise Error(f"{count} 条译文校验失败，详见 {report_path}")
    if game:
        check_game(
            game,
            with_dependencies(root, files) if single else files,
            [c.mod.mod_id for c in catalogs],
        )
    if drafts is not None:
        for name, changes in imports.items():
            atomic_write(output(root, "import", f"{name}.json"), encode(changes))
    if not pack:
        return
    version_text = version or "未指定"
    info = (
        f"{PACKAGE} · CDDA 实验版 {version_text}\n"
        "把 mods 文件夹中需要的 Mod 目录复制到游戏的 data/mods/ 下。\n"
        "更新时请先备份存档，并移走同名旧版 Mod，避免残留文件。\n"
        "汉化协作 https://paratranz.cn/projects/2240\n"
    )
    files["安装说明.txt"] = info.encode()
    files["适配版本.txt"] = (version_text + "\n").encode()
    package = archive(files)
    name = PACKAGE + suffix
    target = output(root, *dest, name + ".zip")
    if drafts is None:
        atomic_write(output(root, f"translations{suffix}.zip"), archive(snapshots))
    summary["sha256"] = hashlib.sha256(package).hexdigest()
    atomic_write(report_path, encode(summary))
    atomic_write(target, package)
    print(f"已生成 {target}")
