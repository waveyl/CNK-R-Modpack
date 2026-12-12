"""Map CDDA's gettext messages back to concrete JSON string locations."""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

from ._vendor.string_extractor import message
from ._vendor.string_extractor.parser import parsers
from .files import Error, decode, encode, source_files

Location = tuple[str | int, ...]
# Older local mods predate ITEM. The same upstream parser handles their fields.
LEGACY_ITEMS = {
    "armor",
    "tool",
    "generic",
    "book",
    "tool_armor",
    "comestible",
    "ammo",
    "magazine",
    "bionic_item",
    "toolmod",
    "pet_armor",
    "engine",
}
PROTECTED = {"id", "ident", "type", "abstract", "copy-from", "dependencies", "flags", "ctxt"}


def pointer(path: Location) -> str:
    return "".join("/" + str(i).replace("~", "~0").replace("/", "~1") for i in path)


@dataclass(frozen=True, order=True)
class Term:
    original: str
    scope: str = ""


@dataclass(frozen=True)
class Hit:
    file: str
    path: Location
    kind: str
    ident: str
    comment: str

    def describe(self, mod: str, link: str) -> str:
        name = f"mods/{mod}/{self.file}"
        url = f"\n{link}/{quote(name)}" if link else ""
        return f"{self.kind} · {self.ident} · {name}#{pointer(self.path)}\n{self.comment}{url}"


@dataclass
class Mod:
    name: str
    files: dict[str, bytes] = field(default_factory=dict)
    terms: dict[Term, list[Hit]] = field(default_factory=lambda: defaultdict(list))
    warnings: list[str] = field(default_factory=list)
    mod_id: str = ""


def leaves(value, prefix=()):
    if isinstance(value, str):
        yield prefix, value
    elif isinstance(value, (dict, list)):
        items = value.items() if isinstance(value, dict) else enumerate(value)
        for key, item in items:
            yield from leaves(item, prefix + (key,))


def parent(obj, path):
    for key in path[:-1]:
        obj = obj[key]
    return obj


def _messages(parser, obj, label):
    # Upstream accumulates process-wide messages for its POT writer. Keep each
    # invocation isolated, including after a malformed input.
    try:
        parser(obj, label)
        for group in message.messages.values():
            for msg in group:
                yield msg.text, msg.context, msg.comments
                if msg.explicit_plural and msg.text_plural:
                    yield msg.text_plural, msg.context, msg.comments
    except (KeyError, TypeError, IndexError, ValueError, AttributeError) as exc:
        raise Error(f"{label} — CDDA 提取器无法解析 {exc!r}") from exc
    finally:
        message.messages.clear()
        message.occurrences.clear()
        message.errors.clear()


def _probe(parser, obj, path, label):
    # An interned string may also appear in an ID or condition. Probe one slot
    # at a time in memory. Never replace every occurrence of a matching string.
    container = parent(obj, path)
    original = container[path[-1]]
    marker = "__modzh_field_probe_34a40c__"
    try:
        container[path[-1]] = marker
        return any(text == marker for text, _, _ in list(_messages(parser, obj, label)))
    finally:
        container[path[-1]] = original


def _scan_object(mod: Mod, file: str, obj: dict, prefix: Location):
    kind = obj.get("type")
    label = f"{mod.name}/{file}#{pointer(prefix)}"
    if not isinstance(kind, str):
        return
    ident = obj.get("id") or obj.get("ident") or obj.get("abstract") or obj.get("result")
    if kind.lower() == "mod_info":
        if not isinstance(ident, str) or not ident or mod.mod_id:
            raise Error(f"{label} — MOD_INFO 必须具有唯一的 id")
        mod.mod_id = ident
    if obj.get("//I18N") is False:
        return
    parser = parsers.get(kind.lower())
    if parser is None and kind.lower() in LEGACY_ITEMS:
        parser = parsers["item"]
    if parser is None:
        mod.warnings.append(f"{label} — 未识别类型 {kind}，保留原文")
        return

    # These fields may be omitted on third-party MOD_INFO objects.
    if kind.lower() == "mod_info":
        obj = {"name": "", "description": "", **obj}
    if kind.lower() == "mutation" and isinstance(obj.get("transform"), dict):
        obj = {**obj, "transform": {"msg_transform": "", **obj["transform"]}}
    entries = list(_messages(parser, obj, label))
    if not entries:
        return
    by_identity = defaultdict(list)
    for path, value in leaves(obj):
        if not any(key in PROTECTED for key in path):
            by_identity[id(value)].append(path)
    fields = {}
    for text, scope, comments in entries:
        if not isinstance(text, str) or not text.strip():
            continue
        paths = by_identity.get(id(text), [])
        if not paths:
            # e.g. recipe categories computed by splitting an identifier.
            mod.warnings.append(f"{label} — 无可回填字段，跳过 {text[:80]!r}")
        for path in paths:
            if len(paths) > 1 and not _probe(parser, obj, path, label):
                continue
            # Gendered gettext variants may refer to one physical string.
            # A localized JSON field can carry only one translation.
            if path in fields and fields[path][0].scope != scope:
                scope = ""
            hit = Hit(file, prefix + path, kind, str(ident or "—"), " / ".join(comments))
            fields[path] = (Term(text, scope or ""), hit)
    for term, hit in fields.values():
        mod.terms[term].append(hit)


def scan(folder: Path) -> Mod:
    mod = Mod(folder.name)
    for file, path in source_files(folder):
        data = path.read_bytes()
        mod.files[file] = data
        if path.suffix.lower() != ".json":
            continue
        document = decode(data, f"{mod.name}/{file}")
        if isinstance(document, dict):
            _scan_object(mod, file, document, ())
        elif isinstance(document, list):
            for index, obj in enumerate(document):
                if not isinstance(obj, dict):
                    raise Error(f"{mod.name}/{file}#/{index} — 必须是 JSON 对象")
                _scan_object(mod, file, obj, (index,))
        else:
            raise Error(f"{mod.name}/{file} — 必须是 JSON 对象或数组")
    if not mod.mod_id:
        raise Error(f"{mod.name} 缺少 MOD_INFO")
    return mod


# The source is already parsed. Locate string tokens without reformatting any
# other fields, JSON whitespace, comments, numbers or line endings.
_COLON = re.compile(rb"\s*:")
_STRING = re.compile(rb'"(?:[^"\\]|\\.)*"')


def render(data: bytes, edits: dict[Location, str], label: str) -> bytes:
    if not edits:
        return data
    document = decode(data, label)
    paths = iter(leaves(document))
    result = bytearray()
    offset = 0
    applied = 0
    for match in _STRING.finditer(data):
        if _COLON.match(data, match.end()):
            continue
        pair = next(paths, None)
        if pair is None:
            raise Error(f"{label} — 字符串位置与 JSON 结构不匹配")
        path, old = pair
        if path not in edits:
            continue
        if decode(match.group(), label) != old:
            raise Error(f"{label} — 无法定位 {pointer(path)}")
        result.extend(data[offset : match.start()])
        result.extend(encode(edits[path]).rstrip(b"\n"))
        offset = match.end()
        applied += 1
    result.extend(data[offset:])
    for path, text in edits.items():
        parent(document, path)[path[-1]] = text
    if applied != len(edits) or decode(result, label) != document:
        raise Error(f"{label} — 回填后结构不一致")
    return bytes(result)
