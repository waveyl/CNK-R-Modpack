"""Per-mod translation matching and the ParaTranz/AI interchange format."""

import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from .extract import Mod, Term
from .files import Error, decode, ensure_plain

Rows = dict[str, dict]
STAGES = {-1, 0, 1, 2, 3, 5, 9}


def read_rows(data: object, label) -> Rows:
    if not isinstance(data, list):
        raise Error(f"{label} — 词库必须是 JSON 数组")
    result = {}
    for index, row in enumerate(data):
        if not isinstance(row, dict) or any(
            not isinstance(row.get(k), str) or not row[k] for k in ("key", "original")
        ):
            raise Error(f"{label}[{index}] — 词条缺失 key 或 original")
        key = row["key"]
        text = row.get("translation", "")
        if text is None:
            text = ""
        if not isinstance(text, str) or not isinstance(row.get("context") or "", str):
            raise Error(f"{label} — {key} 译文或上下文不是字符串")
        stage = row.get("stage", int(bool(text and text != row["original"])))
        if type(stage) is not int or stage not in STAGES:
            raise Error(f"{label} — {key} 未识别审核状态 {stage!r}")
        if key in result:
            raise Error(f"{label} — 重复词条键 {key!r}")
        result[key] = {**row, "translation": text, "stage": stage}
    return result


def load_rows(path: Path, *, required=False) -> Rows:
    ensure_plain(path.parent)
    ensure_plain(path)
    if not required and not path.exists():
        return {}
    return read_rows(decode(path.read_bytes(), path), path)


def term_key(term: Term) -> str:
    value = f"{term.scope}\x04{term.original}" if term.scope else term.original
    return hashlib.md5(value.encode(), usedforsecurity=False).hexdigest()


def _legacy_newlines(row: dict) -> dict:
    # The 2240 importer escaped LF a second time, even in translator-added lines.
    # Check the original digest before decoding. Keep literal backslashes in
    # modern rows, unrelated catalogs, and source strings such as Windows paths.
    if "/Kenan-Structured-Modpack/" not in (row.get("context") or ""):
        return row
    original = row["original"].replace(r"\n", "\n")
    translation = row.get("translation", "").replace(r"\n", "\n")
    if original == row["original"] and translation == row.get("translation", ""):
        return row
    if term_key(Term(original)) != row["key"]:
        return row
    return {**row, "original": original, "translation": translation}


def describe(mod: Mod, term: Term, link: str) -> str:
    hits = mod.terms[term]
    lines = [f"Mod {mod.name} · {len(hits)} 处"]
    if term.scope:
        lines.append("ctxt = " + term.scope)
    lines.extend(hit.describe(mod.name, link) for hit in hits[:5])
    if len(hits) > 5:
        lines.append(f"另有 {len(hits) - 5} 处，见本地提取报告")
    return "\n".join(lines)


@dataclass
class Catalog:
    mod: Mod
    rows: Rows
    terms: dict[str, Term]
    obsolete: list[str]

    @property
    def pending(self) -> Rows:
        return {
            key: {**r, "current": r["translation"], "translation": ""}
            for key, r in self.rows.items()
            if r["stage"] == 0 or (r["stage"] == 1 and not r["translation"].strip())
        }

    def changes(self, drafts: Rows) -> list[dict]:
        pending = self.pending
        changes = []
        for key, draft in drafts.items():
            base = pending.get(key)
            if not base or draft["original"] != base["original"]:
                raise Error(f"{self.mod.name} — 草稿已过期或词条不可覆盖 {key}")
            if draft.get("current") != base["current"] or draft["stage"] != base["stage"]:
                raise Error(f"{self.mod.name} — 词条状态已变动，请重新导出 {key}")
            if draft["translation"].strip():
                changes.append({**self.rows[key], "translation": draft["translation"], "stage": 1})
        return changes


def match(mod: Mod, source: Rows, link: str = "") -> Catalog:
    """Keep historical keys. A single old translation cannot disambiguate contexts."""
    source = {key: _legacy_newlines(row) for key, row in source.items()}
    existing = defaultdict(list)
    for key, row in source.items():
        existing[row["original"]].append(key)
    counts = Counter(term.original for term in mod.terms)
    terms = {}
    rows = {}
    for term in sorted(mod.terms):
        key = term_key(term)
        aliases = existing[term.original]
        if key not in source and len(aliases) == 1 and counts[term.original] == 1:
            old = aliases[0]
            # Never reuse a key known to belong to a different explicit context.
            old_context = source[old].get("context") or ""
            if old == term_key(Term(term.original)) or not re.search(r"(?m)^ctxt = ", old_context):
                key = old
        if key in terms or (key in source and source[key]["original"] != term.original):
            raise Error(f"{mod.name} — 词条键冲突 {key!r}")
        previous = source.get(key, {})
        rows[key] = {
            "key": key,
            "original": term.original,
            "translation": previous.get("translation", ""),
            "context": describe(mod, term, link),
            "stage": previous.get("stage", 0),
        }
        terms[key] = term
    return Catalog(mod, rows, terms, sorted(source.keys() - rows.keys()))


_FORMAT = re.compile(
    r"%(?:%|(?:\d+\$)?[-+#0']*(?:\d+|\*)?(?:\.(?:\d+|\*))?(?:hh|ll|[hljztL])?[diuoxXfFeEgGaAcsp])"
)
_TAG = re.compile(r"</?[a-zA-Z0-9_!?:.\-]+>")


def validate(original: str, translation: str) -> list[str]:
    errors = []
    before, after = _FORMAT.findall(original), _FORMAT.findall(translation)
    if Counter(before) != Counter(after) or (
        [x for x in before if "$" not in x] != [x for x in after if "$" not in x]
    ):
        errors.append("格式占位符或参数顺序不一致")
    tags = _TAG.findall(translation)
    if Counter(_TAG.findall(original)) != Counter(tags):
        errors.append("颜色标签或对话变量不一致")
    depth = 0
    for tag in tags:
        if tag.startswith("<color_"):
            depth += 1
        elif tag == "</color>":
            depth -= 1
        if depth < 0:
            break
    if depth:
        errors.append("颜色标签未配对")
    if "\x00" in translation or "Translation Error" in translation:
        errors.append("包含非法字符或旧翻译错误标记")
    return errors
