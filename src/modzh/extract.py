"""Map CDDA's gettext messages back to concrete JSON string locations."""

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

from ._vendor.string_extractor import message
from ._vendor.string_extractor.parser import parsers
from ._vendor.string_extractor.write_text import write_text, write_variable
from .files import Error, decode, source_files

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
    plural: bool = False

    def describe(self, mod: str, link: str) -> str:
        name = f"mods/{mod}/{self.file}"
        url = f"\n{link}/{quote(name)}" if link else ""
        return f"{self.kind} · {self.ident} · {name}#{pointer(self.path)}\n{self.comment}{url}"


@dataclass
class Mod:
    name: str
    files: dict[str, bytes] = field(default_factory=dict)
    terms: dict[Term, list[Hit]] = field(default_factory=lambda: defaultdict(list))
    plurals: dict[Term, dict[str, Hit]] = field(default_factory=lambda: defaultdict(dict))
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


def _parser_input(obj):
    # Adapt only the parser's view. Field lookup and rendering need the original
    # paths, including extend.entries, and the same string objects.
    kind = obj["type"].lower()
    if kind == "palette" and isinstance(obj.get("signs"), dict):
        # A snippet ID points to text extracted from its own definition.
        signs = {
            key: sign
            for key, sign in obj["signs"].items()
            if "signage" in sign or not sign.get("snippet")
        }
        return {**obj, "signs": signs}
    if kind in {"shopkeeper_whitelist", "shopkeeper_blacklist"} and "copy-from" in obj:
        extra = obj.get("extend", {}).get("entries", [])
        return {**obj, "entries": [*obj.get("entries", []), *extra]}
    return obj


def _objects(value):
    if isinstance(value, dict):
        yield value
        for key, child in value.items():
            if not key.startswith("//"):
                yield from _objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from _objects(child)


def _extra_messages(obj, label):
    """Player-facing fields missing from the bundled CDDA extractor."""
    kind = obj["type"].lower()
    if kind in {"effect_on_condition", "talk_topic", "mission_definition"}:
        for effect in _objects(obj):
            if "u_travel_to_dimension" in effect:
                for key in ("success_message", "fail_message"):
                    write_variable(effect.get(key), label, comment=f"Dimension travel {key}")
    elif kind in {"mapgen", "palette"}:
        for part in _objects(obj):
            marks = part.get("graffiti")
            if isinstance(marks, dict):
                for mark in marks.values():
                    if isinstance(mark, dict):
                        write_text(mark.get("text"), label, comment="Graffiti on the map")
    elif kind == "item_group" and "//modzh:translate_variables" in obj:
        names = obj["//modzh:translate_variables"]
        if not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
            raise Error(f"{label} — //modzh:translate_variables 必须是变量名列表")
        for entry in _objects(obj):
            for variables in entry.get("variables", []):
                for name in names:
                    text = variables.get(name)
                    if isinstance(text, str):
                        write_text(text, label, comment=f"Item variable {name}")


def _messages(parser, obj, label):
    # Upstream accumulates process-wide messages for its POT writer. Keep each
    # invocation isolated, including after a malformed input.
    try:
        parser(_parser_input(obj), label)
        _extra_messages(obj, label)
        for group in message.messages.values():
            for msg in group:
                yield msg.text, msg.context, msg.comments, bool(msg.text_plural)
                if msg.explicit_plural and msg.text_plural:
                    yield msg.text_plural, msg.context, msg.comments, bool(msg.text_plural)
    except (KeyError, TypeError, IndexError, ValueError, AttributeError) as exc:
        raise Error(f"{label} — CDDA 提取器无法解析 {exc!r}") from exc
    finally:
        message.messages.clear()
        message.occurrences.clear()
        message.errors.clear()


def _probe(parser, obj, path, label, scope, plural):
    # An interned string may also appear in an ID or condition. Probe one slot
    # at a time in memory. Never replace every occurrence of a matching string.
    container = parent(obj, path)
    original = container[path[-1]]
    marker = "__modzh_field_probe_34a40c__"
    try:
        container[path[-1]] = marker
        return any(
            text == marker and context == scope and has_plural == plural
            for text, context, _, has_plural in list(_messages(parser, obj, label))
        )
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
    for text, scope, comments, plural in entries:
        if not isinstance(text, str) or not text.strip():
            continue
        paths = by_identity.get(id(text), [])
        if not paths:
            # e.g. recipe categories computed by splitting an identifier.
            mod.warnings.append(f"{label} — 无可回填字段，跳过 {text[:80]!r}")
        for path in paths:
            if len(paths) > 1 and not _probe(parser, obj, path, label, scope, plural):
                continue
            # Gendered gettext variants may refer to one physical string.
            # A localized JSON field can carry only one translation.
            field_scope = scope or ""
            if path in fields and fields[path][0].scope != field_scope:
                field_scope = ""
            hit = Hit(file, prefix + path, kind, str(ident or "—"), " / ".join(comments), plural)
            fields[path] = (Term(text, field_scope), hit)
    for path, (term, hit) in fields.items():
        # Pair only two fields of the same CDDA plural object. Both locations
        # receive the singular translation, so render can fold them into str_sp.
        if hit.plural and path[-1] == "str_pl":
            singular = fields.get((*path[:-1], "str"))
            if singular and singular[1].plural:
                plural = term.original
                term = singular[0]
                if plural != term.original:
                    mod.plurals[term].setdefault(plural, hit)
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


# English typography checks do not describe Chinese quotation marks or dialogue.
# Preserve the translator's literal text via CDDA's per-string annotation.
_STYLE = re.compile(r"""[“”‘’]|\.{3}|[ \t]+(?:$|[\n.!?,;:])""")
_STYLE_KEY = "//NOLINT(cata-text-style)"
_STYLE_NOTE = "Chinese punctuation"
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")
_SPACE = re.compile(r"\s*")


def _replacements(document, edits: dict[Hit, str]):
    """Only translation fields may switch between CDDA's string/object forms."""
    values = {}
    plurals = set()
    styled = set()
    for hit, text in edits.items():
        path = hit.path
        container = parent(document, path)
        if not isinstance(container[path[-1]], str):
            raise Error(f"回填目标不是字符串 {pointer(path)}")
        values[path] = text
        # Item variables carry literal data, not CDDA translation objects.
        if hit.kind.lower() == "item_group" and "variables" in path:
            continue
        structured = path[-1] in ("str", "str_pl", "str_sp")
        if hit.plural:
            if structured:
                plurals.add(path[:-1])
            elif _CJK.search(text):
                values[path] = {"str_sp": text}
        elif _STYLE.search(text):
            if structured:
                if _STYLE_KEY not in container:
                    styled.add(path[:-1])
            else:
                value = {"str": text, _STYLE_KEY: _STYLE_NOTE}
                # An object inside a snippet array is a weighted snippet, whose
                # text member in turn takes a translation object.
                if (
                    hit.kind.lower() == "snippet"
                    and isinstance(path[-1], int)
                    and path[-2] == "text"
                ):
                    value = {"text": value}
                values[path] = value

    for path, text in values.items():
        parent(document, path)[path[-1]] = text
    for path in sorted(plurals | styled, key=pointer):
        obj = parent(document, path)[path[-1]]
        singular = obj.get("str")
        if path in plurals:
            if not singular or obj.get("str_pl", singular) != singular:
                continue
            if "str_pl" not in obj and not _CJK.search(singular):
                continue
            obj["str_sp"] = obj.pop("str")
            obj.pop("str_pl", None)
        if path in styled:
            obj[_STYLE_KEY] = _STYLE_NOTE
        for key in ("str", "str_pl", "str_sp"):
            values.pop((*path, key), None)
        values[path] = obj
    return values


def render(data: bytes, edits: dict[Hit, str], label: str) -> bytes:
    """Replace only selected JSON values, retaining all surrounding source bytes."""
    if not edits:
        return data
    document = decode(data, label)
    values = _replacements(document, edits)
    source = data.decode("utf-8")
    decoder = json.JSONDecoder()
    chunks = []
    offset = 0
    applied = 0

    def skip(i):
        return _SPACE.match(source, i).end()

    def visit(i, value, path):
        nonlocal offset, applied
        if path in values:
            _, end = decoder.raw_decode(source, i)
            chunks.append(source[offset:i])
            chunks.append(
                json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(", ", ": "))
            )
            offset = end
            applied += 1
            return end
        if not isinstance(value, (dict, list)):
            return decoder.raw_decode(source, i)[1]
        cursor = skip(i + 1)
        entries = value.items() if isinstance(value, dict) else enumerate(value)
        for index, (key, child) in enumerate(entries):
            if index:
                cursor = skip(cursor + 1)
            if isinstance(value, dict):
                found, cursor = decoder.raw_decode(source, cursor)
                if found != key:
                    raise Error(f"{label} — 无法定位 {pointer(path)}")
                cursor = skip(skip(cursor) + 1)
            cursor = skip(visit(cursor, child, (*path, key)))
        return cursor + 1

    visit(skip(int(source.startswith("\ufeff"))), document, ())
    chunks.append(source[offset:])
    result = "".join(chunks).encode("utf-8")
    if applied != len(values) or decode(result, label) != document:
        raise Error(f"{label} — 回填后结构不一致")
    return result
