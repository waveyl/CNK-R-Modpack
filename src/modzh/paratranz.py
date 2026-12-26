"""ParaTranz project 2240. Original sync never edits existing strings."""

import io
import time
import zipfile
from pathlib import Path

import httpx

from .catalog import EDITABLE_STAGES, Rows, load_rows, match, read_rows
from .extract import Mod
from .files import Error, atomic_write, decode, encode, ensure_plain, output

PROJECT = "https://paratranz.cn/api/projects/2240"
MAX_EXPORT = 128 * 1024 * 1024
EDIT_LIMIT = 1000  # ParaTranz batchOperateStrings


class ParaTranz:
    def __init__(self, client: httpx.Client, token: str):
        if not token.strip():
            raise Error("未设置 PARATRANZ_TOKEN")
        self.client = client
        token = token.strip()
        self.auth = {
            "Authorization": token if token.lower().startswith("bearer ") else f"Bearer {token}"
        }

    def request(self, method, resource, **kwargs) -> httpx.Response:
        # Retry only explicitly rate-limited writes. After a network failure
        # the server may have already committed a POST; re-list on the next run.
        for attempt in range(4):
            try:
                response = self.client.request(
                    method, PROJECT + resource, headers=self.auth, **kwargs
                )
            except httpx.RequestError as exc:
                if method == "GET" and attempt < 3:
                    time.sleep(2**attempt)
                    continue
                raise Error(f"ParaTranz {method} {resource} 网络错误 {type(exc).__name__}") from exc
            if response.is_success:
                return response
            if attempt < 3 and (
                (response.status_code == 429 and method != "PUT")
                or (method == "GET" and response.status_code >= 500)
            ):
                wait = response.headers.get("Retry-After", "")
                backoff = 60 if response.status_code == 429 else 2 ** (attempt + 1)
                time.sleep(min(90, int(wait)) if wait.isdecimal() else backoff)
                continue
            raise Error(f"ParaTranz {method} {resource} 返回 HTTP {response.status_code}")
        raise AssertionError("unreachable")

    def description(self) -> str:
        data = decode(self.request("GET", "").content, "ParaTranz 项目说明")
        if not isinstance(data, dict) or not isinstance(data.get("desc"), str):
            raise Error("无法读取项目说明")
        return data["desc"]

    def files(self) -> dict[str, int]:
        data = decode(self.request("GET", "/files").content, "ParaTranz 文件列表")
        if not isinstance(data, list):
            raise Error("ParaTranz 文件列表格式异常")
        result = {}
        for info in data:
            if (
                not isinstance(info, dict)
                or not isinstance(info.get("name"), str)
                or type(info.get("id")) is not int
            ):
                raise Error("ParaTranz 文件信息缺失")
            name = info["name"].lstrip("/")
            if name in result:
                raise Error(f"ParaTranz 文件名重复 {name}")
            result[name] = info["id"]
        return result

    def strings(self, file_id: int, *, targets: set[str] | None = None) -> Rows:
        page = 1
        rows = []
        while True:
            response = self.request(
                "GET",
                "/strings",
                # Include hidden entries. They retain their keys and must not be re-added.
                params={"page": page, "pageSize": 800, "file": file_id, "orderBy": "id", "mode": 4},
            )
            payload = decode(response.content, f"ParaTranz 文件 {file_id}")
            if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
                raise Error("ParaTranz 词条列表格式异常")
            pages = payload.get("pageCount")
            if type(pages) is not int or pages < 0 or payload.get("page", page) != page:
                raise Error("ParaTranz 分页信息异常")
            rows.extend(payload["results"])
            if page >= pages:
                if payload.get("rowCount", len(rows)) != len(rows):
                    raise Error("ParaTranz 分页期间词条数变化，请重新同步")
                if targets is not None:
                    rows = [r for r in rows if isinstance(r, dict) and r.get("key") in targets]
                    # Never infer the current review state or translation before a write.
                    if any("stage" not in r or "translation" not in r for r in rows):
                        raise Error("ParaTranz 目标词条缺少审核状态或现译，无法安全回填")
                return read_rows(rows, f"ParaTranz 文件 {file_id}")
            page += 1

    def create_file(self, filename: str, rows: list[dict]) -> httpx.Response:
        return self.request(
            "POST", "/files", files={"file": (filename, encode(rows), "application/json")}
        )

    def edit_translations(self, items: list[dict]):
        # Sending a translation without its stage promotes a draft on ParaTranz.
        if not 1 <= len(items) <= EDIT_LIMIT or any(
            item.keys() != {"id", "translation", "stage"}
            or type(item["id"]) is not int
            or item["id"] <= 0
            or type(item["stage"]) is not int
            or item["stage"] not in EDITABLE_STAGES
            or not isinstance(item["translation"], str)
            or not item["translation"].strip()
            for item in items
        ):
            raise Error("批量回填只接受有效的目标 ID、非空译文和可编辑的原状态")
        self._edit(items)

    def hide_strings(self, ids: list[int]):
        if not 1 <= len(ids) <= EDIT_LIMIT or any(type(i) is not int or i <= 0 for i in ids):
            raise Error("隐藏词条只接受有效的目标 ID")
        if len(set(ids)) != len(ids):
            raise Error("隐藏词条的目标 ID 重复")
        # A status-only operation must never send a translation, even an empty one.
        self._edit([{"id": ident, "stage": -1} for ident in ids])

    def _edit(self, items: list[dict]):
        response = self.request("PUT", "/strings", json={"op": "edit", "items": items})
        ids = decode(response.content, "ParaTranz 回填结果")
        if (
            not isinstance(ids, list)
            or not all(type(i) is int for i in ids)
            or sorted(ids) != sorted(item["id"] for item in items)
        ):
            raise Error("平台返回的更新 ID 与计划不符，请先重新预览")

    def append(self, filename: str, file_id: int | None, rows: list[dict]):
        if not rows:
            return
        if file_id is None:
            self.create_file(filename, rows)
        else:
            for index, row in enumerate(rows):
                # Keep large incremental runs below the project API's rate limit.
                if index:
                    time.sleep(0.15)
                self.request(
                    "POST",
                    "/strings",
                    json={
                        "file": file_id,
                        "key": row["key"],
                        "original": row["original"],
                        "context": row["context"],
                        "translation": "",
                    },
                )

    def download(self) -> bytes:
        # httpx removes Authorization on cross-origin redirects to the export CDN.
        return self.request("GET", "/artifacts/download", follow_redirects=True).content


def pull(root: Path, names: list[str], api: ParaTranz):
    if not names:
        raise Error("请先在 mods/ 放入要下载译文的 Mod")
    selected = {f"utf8/{name}.json" for name in names}
    pending = {}
    try:
        with zipfile.ZipFile(io.BytesIO(api.download())) as export:
            index = {}
            for entry in export.infolist():
                name = entry.filename.replace("\\", "/")
                if name not in selected:
                    continue
                if name in index:
                    raise Error(f"导出包包含重名文件 {name}")
                index[name] = entry
            size = 0
            for name in names:
                entry = index.get(f"utf8/{name}.json")
                if entry is None:
                    raise Error(f"导出包缺少 utf8/{name}.json，请确认平台已重新导出")
                size += entry.file_size
                if size > MAX_EXPORT:
                    raise Error("导出包内容超过大小限制")
                content = export.read(entry)
                rows = read_rows(decode(content, entry.filename), entry.filename)
                path = root / "translations" / f"{name}.json"
                ensure_plain(path.parent)
                ensure_plain(path)
                if not rows:
                    raise Error(f"{name} 远端词库为空，未替换本地快照")
                pending[path] = content
    except (zipfile.BadZipFile, RuntimeError, EOFError) as exc:
        raise Error("ParaTranz 导出包无效，未替换快照") from exc

    # Complete archive validation before replacing any existing file.
    for path, content in pending.items():
        atomic_write(path, content)
        print(f"已下载 {path.name}")


def sync(
    root: Path,
    mods: list[Mod],
    *,
    link: str,
    api: ParaTranz | None,
    dry_run: bool,
    baseline: dict[str, Rows] | None = None,
):
    if api is None and (not dry_run or baseline is None):
        raise Error("离线差异只能用于预览")
    remote = api.files() if api and mods else {}
    planned = []
    report = {}
    for mod in mods:
        filename = f"{mod.name}.json"
        file_id = remote.get(filename)
        if api:
            if file_id is None and any(p.casefold() == filename.casefold() for p in remote):
                raise Error(f"请对齐平台文件名大小写 {filename}")
            previous = api.strings(file_id) if file_id is not None else {}
        else:
            previous = baseline.get(mod.name, {})
        catalog = match(mod, previous, link)
        additions = [row for key, row in catalog.rows.items() if key not in previous]
        obsolete = [{"key": key, "original": previous[key]["original"]} for key in catalog.obsolete]
        report[mod.name] = {
            "new": additions,
            "obsolete": obsolete,
            "plural_reviews": catalog.plural_reviews(),
            "warnings": mod.warnings,
        }
        if api and file_id is None and any(
            r["stage"] != 0 or r["translation"]
            for r in load_rows(root / "translations" / filename).values()
        ):
            # Keep automatic sync from creating an originals-only file before the
            # maintainer has reviewed the initial import of an existing snapshot.
            report[mod.name]["needs_initial_import"] = True
            print(f"{filename} 已有本地快照，等待手动首次导入，跳过新建文件")
        else:
            planned.append((filename, file_id, additions))
        print(
            f"{mod.name}  新增 {len(additions)}  不再使用 {len(obsolete)}（仅报告）  "
            f"单复数待审 {len(report[mod.name]['plural_reviews'])}"
        )
    if baseline is not None:
        for name in sorted(baseline.keys() - report.keys()):
            report[name] = {
                "removed_mod": True,
                "new": [],
                "obsolete": list(baseline[name].values()),
            }
            print(f"{name}  已移除 Mod（仅报告）")
    atomic_write(output(root, "sync.json"), encode(report))
    if not dry_run:
        for filename, file_id, additions in planned:
            api.append(filename, file_id, additions)
            if additions:
                print(f"已向 {filename} 添加 {len(additions)} 条原文")
    return report
