"""Apply reviewed translation edits or explicit hide decisions from one Git commit."""

import re
import subprocess
from pathlib import Path

from .catalog import EDITABLE_STAGES, Rows, _legacy_newlines, load_rows, match, read_rows
from .extract import scan
from .files import Error, atomic_write, decode, encode, mod_dirs, output
from .paratranz import EDIT_LIMIT, ParaTranz


def append_note(root: Path, api: ParaTranz, note: str, *, apply=False):
    note = note.strip()
    if not note:
        raise Error("项目说明不能为空")
    before = api.description()
    present = f"\n{note}\n" in f"\n{before}\n"
    after = before if present else before + ("\n\n" if before else "") + note
    path = output(root, "revisions.json")
    report = {
        "operation": "append-note",
        "note": note,
        "planned": int(not present),
        "verified": present,
    }
    atomic_write(path, encode(report))
    if present:
        print("项目说明已包含此段，跳过")
    elif not apply:
        print("仅预览，拟追加一段项目说明，平台未改动")
    else:
        if api.description() != before:
            raise Error("项目说明已变化，请重新预览")
        api.request("PUT", "", json={"desc": after})
        if api.description() != after:
            raise Error("项目说明回读不符，请核对平台")
        report["verified"] = True
        atomic_write(path, encode(report))
        print("项目说明已追加并回读核对")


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


def hide_changes(folder: Path, before: Rows, after: Rows, current: Rows) -> list[dict]:
    """Only a transition to hidden is an instruction. Never infer it from matching text."""
    catalog = match(scan(folder), current)
    result = []
    for key, new in after.items():
        old = before.get(key)
        if new["stage"] != -1 or (old and old["stage"] == -1):
            continue
        label = f"{folder.name} · {key}"
        new = _legacy_newlines(new)
        old = _legacy_newlines(old) if old else {**new, "stage": 0, "translation": ""}
        if old["stage"] not in (0, 1) or old["translation"] not in ("", old["original"]):
            raise Error(f"{label} 已有译文或审核标记，不能批量隐藏")
        live = catalog.rows.get(key)
        if live and live["stage"] != -1 and live["original"] == new["original"]:
            # A later revision can withdraw part of a batch without touching ParaTranz.
            print(f"跳过当前词库已撤回的隐藏标记 {label}")
            continue
        if (
            not live
            or live["stage"] != -1
            or any(
                old[field] != new[field] or new[field] != live[field]
                for field in ("original", "translation")
            )
        ):
            raise Error(f"{label} 已失效或原文、译文、隐藏标记有变化")
        result.append(
            {
                "key": key,
                "original": old["original"],
                "stage": old["stage"],
                "current": old["translation"],
                "locations": [
                    h.describe(folder.name, "") for h in catalog.mod.terms[catalog.terms[key]]
                ],
            }
        )
    return result


def commit_changes(root: Path, commit: str, selected: str | None, *, hide=False):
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
        edits = (hide_changes if hide else changes)(folder, before, after, current)
        if edits:
            files[filename] = edits
    return commit, files


def _plan(api: ParaTranz, files: dict, *, hide=False):
    remote = api.files()
    targets = {}
    updates = {}
    conflicts = []
    for name, edits in files.items():
        if name not in remote:
            raise Error(f"平台缺少 {name}，请先同步原文或执行首次导入")
        file_id = remote[name]
        rows = api.strings(file_id, targets={edit["key"] for edit in edits})
        for edit in edits:
            key = edit["key"]
            label = f"{name} · {key}"
            if key not in rows:
                if hide:
                    conflicts.append({"file": name, "key": key, "reason": "missing"})
                    continue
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
            if hide:
                # Legacy snapshots sometimes record the original as its own translation
                # while the platform still has a pristine, untranslated row.
                targets[ident] += (row["translation"],)
                if row["original"] != edit["original"]:
                    conflicts.append({"file": name, "key": key, "reason": "original"})
                elif row["stage"] == -1:
                    continue
                elif (row["stage"], row["translation"]) not in (
                    (0, ""),
                    (edit["stage"], edit["current"]),
                ):
                    # Report every conflict without publishing unreviewed translations.
                    conflicts.append(
                        {
                            "file": name,
                            "key": key,
                            "reason": "changed",
                            "stage": row["stage"],
                            "empty": not row["translation"],
                            "same": row["translation"] == row["original"],
                        }
                    )
                else:
                    updates[ident] = {"id": ident, "stage": -1}
                continue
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
    return targets, updates, conflicts


def revise(root: Path, api: ParaTranz, commit: str, selected=None, *, apply=False, hide=False):
    sha, files = commit_changes(root, commit, selected, hide=hide)
    operation = "hide" if hide else "translate"
    report = {"commit": sha, "operation": operation, "files": files, "verified": False}
    path = output(root, "revisions.json")
    atomic_write(path, encode(report))
    if not files:
        print(
            "没有新增的隐藏标记。"
            if hide
            else "没有需回填的译文。新文件使用首次导入，删除或改名不操作平台。"
        )
        return

    def preflight():
        targets, updates, conflicts = _plan(api, files, hide=hide)
        if conflicts:
            report["conflicts"] = conflicts
            atomic_write(path, encode(report))
            raise Error(f"平台有 {len(conflicts)} 条隐藏冲突，已停止，详见 revisions.json")
        return targets, updates

    targets, updates = preflight()
    total = sum(map(len, files.values()))
    action = "隐藏" if hide else "回填"
    print(f"{sha} · 共 {total} 条，已一致 {total - len(updates)} 条，待{action} {len(updates)} 条")
    report["planned"] = len(updates)
    report["planned_ids"] = list(updates)
    atomic_write(path, encode(report))
    while apply and updates:
        batch = list(updates.values())[:EDIT_LIMIT]
        if hide:
            api.hide_strings([item["id"] for item in batch])
        else:
            api.edit_translations(batch)
        # Re-read before any subsequent batch. A rerun skips successful edits.
        actual, remaining = preflight()
        allowed = updates.keys() - {item["id"] for item in batch}
        if actual != targets or not remaining.keys() <= allowed:
            raise Error("回读的目标 ID、译文或状态不符，请重新预览")
        updates = remaining
    report["verified"] = not updates
    atomic_write(path, encode(report))
    print(f"已核对全部目标词条的{action}结果" if report["verified"] else "仅预览，平台未改动")
