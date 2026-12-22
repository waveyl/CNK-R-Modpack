"""Preview, create and read back one ParaTranz file. Never edit an existing file."""

import hashlib
import os
from collections import Counter
from html import escape
from pathlib import Path

import httpx

from modzh.catalog import Rows, _legacy_newlines, load_rows, match
from modzh.cli import source_link
from modzh.extract import scan
from modzh.files import Error, atomic_write, encode, mod_dirs, output
from modzh.paratranz import ParaTranz

CONTENT = ("original", "translation", "stage")
FIELDS = (*CONTENT, "context")


def snapshot(root: Path, name: str, report: dict | None = None) -> Rows:
    if not name:
        raise Error("请指定一个 Mod 目录名")
    (folder,) = mod_dirs(root, name)
    rows = load_rows(root / "translations" / f"{name}.json", required=True)
    mod = scan(folder)
    catalog = match(mod, rows, source_link(root))
    if not rows.keys() & catalog.rows.keys():
        raise Error("词库与当前 Mod 没有共有键，请检查文件归属")
    if report is not None:
        report["new_originals"] = sorted(catalog.rows.keys() - rows.keys())
        report["ignored_obsolete"] = catalog.obsolete
    for key, current in catalog.rows.items():
        text = current["translation"]
        if text and catalog.check_text(key, text)[1]:
            raise Error(f"原文与译文格式不一致 {key}")
        # Preserve previously reviewed source links, including their commit.
        if (row := rows.get(key)) and row.get("context"):
            current["context"] = row["context"]
    return catalog.rows


def compare(expected: Rows, actual: Rows, fields=FIELDS) -> dict:
    shared = sorted(expected.keys() & actual.keys())
    return {
        "shared": len(shared),
        "only_snapshot": sorted(expected.keys() - actual.keys()),
        "only_remote": sorted(actual.keys() - expected.keys()),
        "changed": {
            field: [k for k in shared if expected[k].get(field) != actual[k].get(field)]
            for field in fields
        },
    }


def digest(rows: Rows, fields=FIELDS) -> str:
    # Exclude server-side ownership, ordering and edit timestamps.
    data = [[k, *(rows[k].get(f) for f in fields)] for k in sorted(rows)]
    return hashlib.sha256(encode(data)).hexdigest()


def verify_contexts(expected: Rows, remote: Rows) -> tuple[Rows, list[str]]:
    # ParaTranz HTML-escapes context on import. Accept exactly one encoding
    # of the expected text. Never decode user input or change in-game strings.
    verified = remote.copy()
    escaped = []
    for key in sorted(expected.keys() & remote.keys()):
        context = expected[key].get("context")
        actual = remote[key].get("context")
        if context and actual != context and actual == escape(context, quote=False):
            verified[key] = {**remote[key], "context": context}
            escaped.append(key)
    return verified, escaped


def initialize(root: Path, api: ParaTranz, name: str, previous="", confirmation=""):
    alignment = {}
    rows = snapshot(root, name, alignment)
    filename = f"{name}.json"
    files = api.files()
    if any(n != filename and n.casefold() == filename.casefold() for n in files):
        raise Error("已有大小写不同的同名平台文件")
    if previous and (previous == filename or previous not in files):
        raise Error("旧文件必须存在且与新文件不同")

    report = {
        **alignment,
        "filename": filename,
        "total": len(rows),
        "stages": dict(Counter(r["stage"] for r in rows.values())),
        "snapshot_sha256": digest(rows),
        "previous": previous,
    }
    path = output(root, "initial-catalog.json")
    print(f"{filename}  共 {len(rows)} 条  各状态数量 {report['stages']}")
    print(
        f"补充未译原文 {len(report['new_originals'])} 条  忽略旧键 {len(report['ignored_obsolete'])} 条"
    )
    # Bind approval to the data to be imported and relevant prior translations.
    # Moving a source link, reordering rows or editing an old-only key is harmless.
    approval = [filename, digest(rows, CONTENT), previous]
    if previous:
        old = {k: _legacy_newlines(v) for k, v in api.strings(files[previous]).items()}
        if not old:
            raise Error("旧文件为空，无法核对")
        diff = compare(rows, old, CONTENT)
        report["previous_id"] = files[previous]
        report["previous_sha256"] = digest(old)
        shared = {k: old[k] for k in rows.keys() & old.keys()}
        approval.extend([files[previous], digest(shared, CONTENT)])
        report["comparison"] = diff
        print(
            f"旧文件 {previous}  共有 {diff['shared']} 条  仅旧文件 {len(diff['only_remote'])} 条"
        )
        print("共有词条差异", {k: len(v) for k, v in diff["changed"].items()})
        if diff["changed"]["original"] or diff["changed"]["stage"]:
            atomic_write(path, encode(report))
            raise Error("共有键的原文或审核状态有变动，先核对差异")
        if set(report["new_originals"]) & set(diff["changed"]["translation"]):
            atomic_write(path, encode(report))
            raise Error("快照缺少旧文件中已有译文的共有键，请先核对")

    fingerprint = hashlib.sha256(encode(approval)).hexdigest()
    report["confirmation"] = fingerprint
    atomic_write(path, encode(report))
    file_id = files.get(filename)
    if file_id is None:
        if not confirmation:
            print(f"仅预检。核对报告后可用以下 SHA-256 确认首次导入\n{fingerprint}")
            return report
        if confirmation != fingerprint:
            raise Error("确认值不匹配，快照或平台旧文件可能已变化，请重新预检")
        # The create endpoint rejects name conflicts, even if a file appeared
        # between the initial GET and this request. No fallback to an update.
        response = api.create_file(filename, list(rows.values()))
        if response.status_code == 204:
            raise Error("平台未创建文件")
        file_id = api.files().get(filename)
        if file_id is None or file_id != response.json().get("file", {}).get("id"):
            raise Error("平台创建结果与文件列表不一致，请只读核查")
        print(f"已创建 {filename}  ID {file_id}")
        report["created"] = True
    else:
        print("文件已存在，仅回读核对，不作修改")
        report["created"] = False

    report["file_id"] = file_id
    atomic_write(path, encode(report))
    remote = api.strings(file_id)
    report["remote_sha256"] = digest(remote)
    verified, escaped = verify_contexts(rows, remote)
    report["escaped_contexts"] = escaped
    report["verified_sha256"] = digest(verified)
    check = report["verification"] = compare(rows, verified)
    if escaped:
        print(f"平台对 {len(escaped)} 条上下文进行了 HTML 转义，已逐条核对")
    report["remote_stages"] = dict(Counter(r["stage"] for r in remote.values()))
    if previous:
        after = {k: _legacy_newlines(v) for k, v in api.strings(files[previous]).items()}
        report["previous_unchanged"] = digest(after) == report["previous_sha256"]
        current = {k: after[k] for k in rows.keys() & after.keys()}
        report["shared_unchanged"] = digest(current, CONTENT) == digest(shared, CONTENT)
    atomic_write(path, encode(report))
    if check["only_snapshot"] or any(check["changed"][field] for field in CONTENT):
        raise Error("新文件回读不一致，详见核对报告。未覆盖平台数据")
    if previous and not report["shared_unchanged"]:
        raise Error("导入期间旧文件的共有词条发生变化，请核查")
    if check["only_remote"] or check["changed"]["context"]:
        print(
            f"仅提示：平台额外键 {len(check['only_remote'])} 条，上下文差异 {len(check['changed']['context'])} 条"
        )
    print(f"已核对 {file_id} 的 {len(rows)} 个目标键、原文、译文和状态")
    return report


if __name__ == "__main__":
    try:
        with httpx.Client(timeout=90) as client:
            initialize(
                Path.cwd(),
                ParaTranz(client, os.environ.pop("PARATRANZ_TOKEN", "")),
                os.environ["MOD"],
                os.getenv("PREVIOUS", ""),
                os.getenv("CONFIRMATION", "").strip(),
            )
    except Error as exc:
        raise SystemExit(str(exc)) from None
