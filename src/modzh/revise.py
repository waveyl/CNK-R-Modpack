"""Push only the translations changed by one reviewed Git commit."""

import re
import subprocess
from pathlib import Path

from .catalog import EDITABLE_STAGES, Rows, _legacy_newlines, load_rows, match, read_rows
from .extract import scan
from .files import Error, atomic_write, decode, encode, mod_dirs, output
from .paratranz import EDIT_LIMIT, ParaTranz


def changes(folder: Path, before: Rows, after: Rows, current: Rows) -> list[dict]:
    """Ignore order, metadata and removed terms. Never infer a change from platform drift."""
    catalog = match(scan(folder), current)
    result = []
    for key, new in after.items():
        old = before.get(key)
        if old and old["translation"] == new["translation"]:
            continue
        if not old and not new["translation"].strip():
            continue
        label = f"{folder.name} · {key}"
        if key not in catalog.terms:
            print(f"跳过已失效词条 {label}")
            continue
        new = _legacy_newlines(new)
        # An added key can fill a freshly synced blank, never a prior translation.
        old = _legacy_newlines(old) if old else {**new, "translation": ""}
        for field in ("original", "stage"):
            if old[field] != new[field] or new[field] != catalog.rows[key][field]:
                raise Error(f"{label} 的原文或状态已变化，不能作为纯译文回填")
        text = new["translation"]
        if text == old["translation"]:
            continue
        if text != catalog.rows[key]["translation"]:
            raise Error(f"{label} 的译文已被后续修改")
        if not text.strip() or new["stage"] not in EDITABLE_STAGES:
            raise Error(f"{label} 不能通过回填清空译文或修改隐藏、锁定词条")
        _, issues = catalog.check_text(key, text)
        if issues:
            raise Error(f"{label} — {', '.join(issues)}")
        result.append(
            {
                "key": key,
                "original": new["original"],
                "stage": new["stage"],
                "current": old["translation"],
                "translation": text,
            }
        )
    return result


def commit_changes(root: Path, commit: str, selected: str | None):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root)

    if not commit:
        commit = git("rev-parse", "HEAD").decode().strip()
    if not re.fullmatch("[a-f0-9]{40}", commit):
        raise Error("请提供完整的提交 SHA，或留空使用当前提交")
    git("merge-base", "--is-ancestor", commit, "HEAD")
    parent = commit + "^1"
    paths = (
        git(
            "diff",
            "--no-renames",
            "--name-only",
            "-z",
            "--diff-filter=M",
            parent,
            commit,
            "--",
            "translations/",
        )
        .decode()
        .split("\0")
    )
    files = {}
    for folder in mod_dirs(root, selected):
        filename = f"{folder.name}.json"
        path = "translations/" + filename
        if path not in paths:
            continue
        before, after = (
            read_rows(decode(git("show", f"{ref}:{path}"), path), path) for ref in (parent, commit)
        )
        current = load_rows(root / path, required=True)
        edits = changes(folder, before, after, current)
        if edits:
            files[filename] = edits
    return commit, files


def _plan(api: ParaTranz, files: dict):
    remote = api.files()
    targets = {}
    updates = {}
    for name, edits in files.items():
        if name not in remote:
            raise Error(f"平台缺少 {name}，请先同步原文或执行首次导入")
        file_id = remote[name]
        rows = api.strings(file_id, targets={edit["key"] for edit in edits})
        for edit in edits:
            key = edit["key"]
            label = f"{name} · {key}"
            if key not in rows:
                raise Error(f"平台缺少 {label}，请先同步原文")
            row = _legacy_newlines(rows[key])
            ident = row.get("id")
            owner = row.get("file", file_id)
            if isinstance(owner, dict):
                owner = owner.get("id", file_id)
            if (
                type(ident) is not int
                or ident <= 0
                or owner != file_id
                or row.get("fileId", file_id) != file_id
                or ident in targets
            ):
                raise Error(f"{label} 的平台 ID 或文件归属异常")
            targets[ident] = (file_id, name, key)
            if row["original"] != edit["original"] or row["stage"] != edit["stage"]:
                raise Error(f"{label} 的平台原文或审核状态已经变动")
            if row["translation"] == edit["translation"]:
                continue
            if row["translation"] != edit["current"]:
                raise Error(f"{label} 的平台译文已被其他人修改，请先核对")
            updates[ident] = {
                "id": ident,
                "stage": row["stage"],
                "translation": edit["translation"],
            }
    return targets, updates


def revise(root: Path, api: ParaTranz, commit: str, selected=None, *, apply=False):
    sha, files = commit_changes(root, commit, selected)
    report = {"commit": sha, "files": files, "verified": False}
    path = output(root, "revisions.json")
    atomic_write(path, encode(report))
    if not files:
        print("没有需回填的译文。新文件使用首次导入，删除或改名不操作平台。")
        return
    # Preflight every selected file before issuing any write.
    targets, updates = _plan(api, files)
    total = sum(map(len, files.values()))
    print(f"{sha} · 共 {total} 条，已一致 {total - len(updates)} 条，待回填 {len(updates)} 条")
    report["planned"] = len(updates)
    atomic_write(path, encode(report))
    while apply and updates:
        batch = list(updates.values())[:EDIT_LIMIT]
        api.edit_translations(batch)
        # Re-read before any subsequent batch. A rerun skips successful edits.
        actual, remaining = _plan(api, files)
        allowed = updates.keys() - {item["id"] for item in batch}
        if actual != targets or not remaining.keys() <= allowed:
            raise Error("回读的目标 ID 或译文不符，请重新预览")
        updates = remaining
    report["verified"] = not updates
    atomic_write(path, encode(report))
    print("已核对全部目标译文和原状态" if report["verified"] else "仅预览，平台未改动")
