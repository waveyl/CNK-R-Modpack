"""Command line entry point, also used by GitHub Actions."""

import argparse
import gettext
import os
import re
import subprocess
import sys
from pathlib import Path

import httpx

from .build import build
from .catalog import load_rows, match
from .extract import pointer, scan
from .files import Error, atomic_write, encode, mod_dirs, output
from .paratranz import ParaTranz, pull, sync
from .revise import append_note, revise


def parser():
    cli = argparse.ArgumentParser(prog="modzh", description="CNK-R-Modpack 汉化工具")
    sub = cli.add_subparsers(required=True, dest="command")
    for name, help_text in {
        "extract": "提取 ParaTranz 原文和字段位置",
        "sync": "只向 ParaTranz 添加新原文",
        "revise": "核对译文、隐藏标记或追加项目说明，显式指定 --apply 才写入",
        "pull": "下载并验证 ParaTranz 已导出的词库",
        "pending": "导出可交给 AI 的待译文件",
        "check": "校验文本与结构，可额外运行 CDDA",
        "build": "使用本地快照离线打包",
    }.items():
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--mod", metavar="目录名", help="只处理一个 Mod")
        if name == "revise":
            p.add_argument(
                "--commit", default="", help="完整的提交 SHA，默认 HEAD，与第一父提交比较"
            )
            mode = p.add_mutually_exclusive_group()
            mode.add_argument("--hide", action="store_true", help="仅处理提交中新标为隐藏的原文")
            mode.add_argument("--append-note", help="仅追加一段项目说明，不修改词条")
            p.add_argument("--apply", action="store_true", help="执行已核对的操作，默认只预览")
        if name == "sync":
            p.add_argument("--dry-run", action="store_true", help="只查看新增和失效词条")
            compare = p.add_mutually_exclusive_group()
            compare.add_argument(
                "--baseline", type=Path, help="离线对比另一个检出目录，须配合 --dry-run"
            )
            compare.add_argument("--changed-since", help="只同步指定提交至 HEAD 有变动的 Mod")
        if name == "check":
            p.add_argument("--drafts", type=Path, help="校验手工填写的待译文件目录，生成导入文件")
            p.add_argument(
                "--base-mo", type=Path, help="用本体简中 .mo 列出可复核的匹配项，不改词库"
            )
        if name in {"check", "build"}:
            p.add_argument("--game", type=Path, help="额外用本地 CDDA 可执行文件检查 Mod")
        if name == "build":
            p.add_argument("--version", default="", help="目标实验版号 YYYY-MM-DD-HHMM")
    return cli


def source_link(root: Path) -> str:
    def git(*args):
        try:
            return subprocess.check_output(
                ["git", *args], cwd=root, text=True, stderr=subprocess.DEVNULL
            ).strip()
        except (OSError, subprocess.CalledProcessError):
            return ""

    repo = os.getenv("GITHUB_REPOSITORY", "")
    sha = os.getenv("GITHUB_SHA", "")
    if not repo:
        url = git("remote", "get-url", "origin").removesuffix(".git")
        if url.startswith(("https://github.com/", "git@github.com:")):
            repo = url.removeprefix("https://github.com/").removeprefix("git@github.com:")
        sha = git("rev-parse", "HEAD")
    if re.fullmatch(r"[\w.-]+/[\w.-]+", repo) and re.fullmatch("[a-f0-9]{40}", sha):
        return f"https://github.com/{repo}/blob/{sha}"
    return ""


def export(root, catalog, command):
    mod = catalog.mod
    if command == "pending":
        rows = list(catalog.pending.values())
    else:
        rows = list(catalog.rows.values())
        locations = {
            key: [f"{h.file}#{pointer(h.path)}" for h in mod.terms[term]]
            for key, term in catalog.terms.items()
        }
        atomic_write(
            output(root, "locations", f"{mod.name}.json"),
            encode(
                {
                    "fields": locations,
                    "warnings": mod.warnings,
                    "obsolete": catalog.obsolete,
                    "plural_reviews": catalog.plural_reviews(),
                }
            ),
        )
    dest = output(root, command, f"{mod.name}.json")
    atomic_write(dest, encode(rows))
    print(f"已导出 {len(rows)} 条  {dest}")


def run(root: Path, args):
    action = args.command
    if action == "revise":
        with httpx.Client(timeout=90) as client:
            api = ParaTranz(client, os.getenv("PARATRANZ_TOKEN", ""))
            if args.append_note is not None:
                if args.commit or args.mod:
                    raise Error("追加项目说明时请留空提交和 Mod")
                append_note(root, api, args.append_note, apply=args.apply)
            else:
                revise(root, api, args.commit, args.mod, apply=args.apply, hide=args.hide)
        return
    folders = mod_dirs(root, args.mod)
    if action == "sync" and args.changed_since is not None:
        if not re.fullmatch("[0-9a-f]{40}", args.changed_since):
            raise Error("请指定完整的基准提交 SHA")
        diff = ["git", "diff", "--no-renames", "--name-only", "-z"]
        paths = subprocess.check_output(
            [*diff, args.changed_since, "HEAD", "--", "mods/"], cwd=root
        ).decode("utf-8")
        changed = {p.split("/", 2)[1] for p in paths.split("\0") if p.startswith("mods/")}
        folders = [folder for folder in folders if folder.name in changed]
    if action == "pull":
        with httpx.Client(timeout=60) as client:
            api = ParaTranz(client, os.getenv("PARATRANZ_TOKEN", ""))
            pull(root, [p.name for p in folders], api)
        return
    mods = [scan(folder) for folder in folders]
    if len({m.mod_id for m in mods}) != len(mods):
        raise Error("多个 Mod 声明了相同的 MOD_INFO id")
    link = source_link(root)
    if action == "sync":
        if args.baseline:
            if not args.dry_run:
                raise Error("--baseline 必须配合 --dry-run")
            old = {
                path.name: match(scan(path), {}).rows
                for path in mod_dirs(args.baseline, None)
                if not args.mod or path.name == args.mod
            }
            sync(root, mods, link=link, api=None, dry_run=True, baseline=old)
        elif mods:
            with httpx.Client(timeout=60) as client:
                api = ParaTranz(client, os.getenv("PARATRANZ_TOKEN", ""))
                sync(root, mods, link=link, api=api, dry_run=args.dry_run)
        else:
            print("没有需要同步的 Mod，平台词条不变")
        return
    catalogs = [
        match(mod, load_rows(root / "translations" / f"{mod.name}.json"), link) for mod in mods
    ]
    if action in {"extract", "pending"}:
        for catalog in catalogs:
            export(root, catalog, action)
        return
    if action == "check" and args.base_mo:
        with args.base_mo.open("rb") as stream:
            language = gettext.GNUTranslations(stream)
        matches = {c.mod.name: list(c.base_matches(language)) for c in catalogs}
        path = output(root, "base-matches.json")
        atomic_write(path, encode(matches))
        print(f"本体译文匹配结果（含已隐藏项），请逐组核对用途 {path}")
    imports = {}
    if action == "check" and args.drafts is not None:
        # Validate manual edits in memory. A build always reads the original snapshots.
        for catalog in catalogs:
            filename = f"{catalog.mod.name}.json"
            changes = catalog.changes(load_rows(args.drafts / filename, required=True))
            imports[filename] = changes
            catalog.rows.update((r["key"], r) for r in changes)
    build(
        root,
        catalogs,
        pack=action == "build",
        version=getattr(args, "version", ""),
        single=bool(args.mod),
        game=args.game,
        report_name="import-report" if imports else "report",
    )
    for filename, changes in imports.items():
        atomic_write(output(root, "import", filename), encode(changes))


def main(argv=None):
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            if not stream.isatty() and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    try:
        run(Path.cwd(), args)
    except (Error, OSError, UnicodeError, subprocess.SubprocessError) as exc:
        print(f"错误 — {exc}", file=sys.stderr)
        return 1
    return 0
