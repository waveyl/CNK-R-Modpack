"""Generate the Backrooms Smiler item filters from the selected CDDA data and pack."""

import struct
from collections import defaultdict
from functools import cache
from pathlib import Path

from .files import Error, atomic_write, decode, encode, ensure_plain, mod_dirs, source_files

MOD = "backrooms_expanded"
DIRECTORY = "Backrooms_Expanded"
SOURCE = f"mods/{DIRECTORY}/items/smiler_lights.generated.json"
UV = "br_uv_torch_on"
FLASHLIGHT = "flashlight_on"


def _objects(path):
    obj = decode(path.read_bytes(), path)
    return obj if isinstance(obj, list) else [obj]


def _folders(root, data):
    """Read each definition in its own mod, including optional interaction folders."""
    core, builtin = data / "json", data / "mods"
    for folder in (core, builtin):
        if not folder.is_dir():
            raise Error(f"{folder} 缺少 CDDA 数据，无法生成强光清单")
    yield "dda", [], core
    for folder in [*sorted(builtin.iterdir()), *mod_dirs(root, None)]:
        info = folder / "modinfo.json"
        if not folder.is_dir() or folder.name.startswith("."):
            continue
        ensure_plain(folder)
        ensure_plain(info)
        if not info.is_file():
            raise Error(f"{info} 缺少 Mod 定义")
        entries = [
            obj for obj in _objects(info) if isinstance(obj, dict) and obj.get("type") == "MOD_INFO"
        ]
        if not entries:
            raise Error(f"{info} 缺少 MOD_INFO")
        for obj in entries:
            name = obj.get("id")
            requires = obj.get("dependencies", [])
            if not isinstance(name, str) or not name or not isinstance(obj.get("path", ""), str):
                raise Error(f"{info} 的 Mod ID 或 path 无效")
            if not isinstance(requires, list) or not all(isinstance(x, str) for x in requires):
                raise Error(f"{info} 的 {name} 依赖列表无效")
            if name == "dda" and folder.parent == builtin:
                continue  # data/mods/dda points to data/json
            base = folder / obj.get("path", "")
            if not base.is_dir() or not base.resolve().is_relative_to(folder.resolve()):
                raise Error(f"{info} 的 {name} 数据目录无效 {base}")
            yield name, requires, base


def _load(root, data):
    definitions = {}
    deps = {}
    for owner, requires, base in _folders(root, data):
        if owner in deps:
            raise Error(f"{base} 重复的 Mod ID {owner}")
        deps[owner] = requires
        for filename, path in source_files(base):
            if path.suffix.lower() != ".json":
                continue
            parts = filename.split("/")
            layer = (owner,)
            if "mod_interactions" in parts:
                layer += (parts[parts.index("mod_interactions") + 1],)
            for obj in _objects(path):
                if not isinstance(obj, dict) or obj.get("type") != "ITEM":
                    continue
                ids = obj.get("id", obj.get("abstract"))
                for item in ids if isinstance(ids, list) else [ids]:
                    if not isinstance(item, str) or not item:
                        raise Error(f"{path} 缺少有效的物品 ID")
                    key = layer, item
                    if key in definitions:
                        raise Error(f"{path} 的 {item} 与 {definitions[key][1]} 在同一层重复定义")
                    definitions[key] = obj, path
    return definitions, deps


def _brightness(obj, base, label):
    """None distinguishes a missing field from an explicit switch to light = 0."""
    # generic_factory.h optional() short-circuits after the first match.
    if "light" in obj:
        if type(obj["light"]) is not int or obj["light"] < 0:
            raise Error(f"{label} 的 light 必须是非负整数")
        return obj["light"]
    for field in ("proportional", "relative"):
        edits = obj.get(field, {})
        if not isinstance(edits, dict) or "light" not in edits:
            continue
        amount = edits["light"]
        if field == "relative" and type(amount) is int:
            value = (base or 0) + amount
        elif (
            field == "proportional" and type(amount) in (int, float) and amount > 0 and amount != 1
        ):
            value = int((base or 0) * amount)
        else:
            raise Error(f"{label} 的 {field}.light 无效")
        if value < 0:
            raise Error(f"{label} 的 light 不能为负数")
        return value
    return base


def _resolve(definitions, deps):
    """Apply copy-from within a mod, then fall back to its dependencies, never siblings."""

    @cache
    def layers(layer):
        order = []

        def visit(name, stack):
            if name in stack:
                raise Error(f"Mod 循环依赖 {stack + (name,)}")
            if name not in order:
                for parent in deps.get(name, []):
                    visit(parent, stack + (name,))
                order.append(name)

        for name in ("dda", *layer):
            visit(name, ())
        return list(dict.fromkeys([layer, *((name,) for name in reversed(order))]))

    visiting = set()

    @cache
    def resolve(layer, item):
        obj, path = definitions[layer, item]
        label = f"{path} 的 {item}"
        if (layer, item) in visiting:
            raise Error(f"{label} 存在 copy-from 循环")
        visiting.add((layer, item))
        value = None
        if "copy-from" in obj:
            parent = obj["copy-from"]
            if not isinstance(parent, str) or not parent:
                raise Error(f"{label} 的 copy-from 必须是物品 ID")
            for source in layers(layer):
                if (source, parent) == (layer, item):
                    continue  # a same-ID override inherits from a lower layer
                if (source, parent) in definitions:
                    value = resolve(source, parent)
                    break
            else:
                raise Error(f"{label} 找不到 copy-from 父项 {parent}")
        visiting.remove((layer, item))
        return _brightness(obj, value, label)

    return {key: resolve(*key) for key in definitions if "id" in definitions[key][0]}


def radius(light):
    """Last clear-air tile receiving >= 50. Match lightmap.cpp's fastexp, including d=5."""

    def bits(i):
        return struct.unpack("=f", struct.pack("=i", int(i)))[0]

    for d in range(1, 61):
        offset = 6051102 * (2.3 / 60) * d
        falloff = bits(1056478197 + offset) / bits(1056478197 - offset)
        if light / (falloff * d) < 50:
            return d - 1
    return 60


def _validate_lamps(definitions, values):
    for owner, on in (("dda", FLASHLIGHT), (MOD, UV)):
        off = on.removesuffix("_on")
        key = ((owner,), on)
        if key not in values or (values[key] or 0) <= 0:
            path = definitions.get(key, (None, owner))[1]
            raise Error(f"{path} 缺少有效的 {on} 或其 light 字段")
        obj, path = definitions[key]
        base, base_path = definitions.get(((owner,), off), ({}, owner))
        actions = base.get("use_action", [])
        if not isinstance(actions, list):
            actions = [actions]
        if not any(isinstance(a, dict) and a.get("target") == on for a in actions):
            raise Error(f"{base_path} 的 {off} 无法切换到 {on}")
        flags = obj.get("flags")
        if (
            not isinstance(flags, list)
            or obj.get("revert_to") != off
            or "SPAWN_ACTIVE" not in flags
        ):
            raise Error(f"{path} 的 {on} 缺少开启状态或关闭目标 {off}")
        if on == UV and ("UV_LIGHT" not in flags or "UV_LIGHT" in base.get("flags", [])):
            raise Error(f"{path} 应当仅在 {UV} 开启时带有 UV_LIGHT")
    return values[("dda",), FLASHLIGHT]


def _groups(values, sources):
    """One pass over each inventory/area. Optional IDs never enable unrelated namesakes."""
    owners = defaultdict(list)
    for layer, item in values:
        owners[item].append(layer)
    groups = defaultdict(list)
    for (layer, item), light in sorted(sources.items()):
        required = tuple(x for x in layer if x not in ("dda", MOD, "backrooms"))
        # A dimmer definition in an unrelated mod may win by load order.
        # In ambiguous combinations skip that source instead of burning through it.
        excluded = set()
        for other in owners[item]:
            if other == layer or values[other, item] == light:
                continue
            excluded.update(x for x in other if x not in (*layer, "dda", MOD, "backrooms"))
        groups[radius(light), required, tuple(sorted(excluded))].append(item)
    return sorted(groups.items())


def _search(groups, carried):
    filters = []
    for (limit, required, excluded), items in groups:
        # The filter's beta is the item. CDDA creates a fresh dialogue for the
        # condition, so it cannot see the caller's context variables.
        distance = "u_cnkr_br_dist" if carried else "distance('u', 'npc')"
        checks = [{"math": [f"{distance} <= {limit}"]}]
        checks.extend({"mod_is_loaded": mod} for mod in required)
        checks.extend({"not": {"mod_is_loaded": mod}} for mod in excluded)
        entry = {
            "id": sorted(items),
            "condition": checks[0] if len(checks) == 1 else {"and": checks},
        }
        if carried:
            entry["held_only"] = True
        filters.append(entry)
    return filters


def _render(values, sources, manifest):
    groups = _groups(values, sources)
    max_range = max(key[0] for key, _ in groups)
    if max_range < 1:
        raise Error("强光清单中没有能照到相邻格的物品")
    ground = {
        "u_map_run_item_eocs": "all",
        "max_radius": max_range,
        "search_data": _search(groups, False),
        "true_eocs": ["EOC_CNKR_BR_CHECK_LIGHT"],
    }
    return encode(
        [
            {
                "type": "effect_on_condition",
                "id": "EOC_CNKR_BR_NEARBY_LIGHTS",
                "//": {"generator": "modzh.smiler_lights", "sources": manifest},
                "effect": [
                    {
                        "u_run_npc_eocs": ["EOC_CNKR_BR_NPC_LIGHT"],
                        "local": True,
                        "npc_range": max(max_range, 10),
                    },
                    {"if": {"math": ["u_cnkr_br_burn == 0"]}, "then": ground},
                ],
            },
            {
                "type": "effect_on_condition",
                "id": "EOC_CNKR_BR_EQUIPPED_LIGHTS",
                "condition": {"math": [f"u_cnkr_br_dist <= {max_range}"]},
                "effect": [
                    {
                        "u_run_inv_eocs": "all",
                        "search_data": _search(groups, True),
                        "true_eocs": ["EOC_CNKR_BR_CHECK_LIGHT"],
                    }
                ],
            },
        ]
    )


def _key(layer, item):
    return "/".join((*layer, item))


def generate(root: Path, data: Path, previous: bytes | None):
    old = {}
    if previous is not None:
        try:
            header = decode(previous, SOURCE)[0]["//"]
            old = header["sources"]
            if header["generator"] != "modzh.smiler_lights" or not isinstance(old, dict) or not old:
                raise ValueError
        except (KeyError, ValueError, IndexError, TypeError) as exc:
            raise Error(f"{SOURCE} 不是有效的原有强光清单") from exc

    definitions, deps = _load(root, data)
    values = _resolve(definitions, deps)
    threshold = _validate_lamps(definitions, values)
    sources = {}
    for key, light in values.items():
        _, item = key
        if light is None and _key(*key) in old:
            raise Error(f"{definitions[key][1]} 中 {item} 的 light 字段消失且未继承")
        if item != UV and light is not None and light >= threshold:
            sources[key] = light
    manifest = {_key(*k): v for k, v in sorted(sources.items())}
    changes = [
        f"{k} {old.get(k, '—')} → {manifest.get(k, '—')}"
        for k in sorted(old.keys() | manifest.keys())
        if old.get(k) != manifest.get(k)
    ]
    if not manifest or 3 * len(manifest) <= 2 * len(old):
        raise Error(
            f"{SOURCE} 强光清单异常缩减 {len(old)} → {len(manifest)}，请核对数据目录和字段。"
            + "、".join(changes)
        )
    return _render(values, sources, manifest), changes


def refresh(root: Path, data: Path, *, write: bool, artifact: Path | None = None):
    path = root / SOURCE
    ensure_plain(path)
    previous = path.read_bytes() if path.is_file() else None
    if previous is None and artifact is not None:
        raise Error(f"{SOURCE} 缺少仓库基准，无法检查强光清单是否异常缩减")
    result, changes = generate(root, data, previous)
    changed = result != previous
    if changed:
        if artifact is not None:
            atomic_write(artifact, result)
        if write:
            atomic_write(path, result)
    return result, changes, changed
