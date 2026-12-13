"""Resolve one public CDDA release. Never build an arbitrary branch or fork."""

import json
import os
import re
import subprocess
from pathlib import Path

PREFIX = "cdda-experimental-"
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}-\d{4}", re.ASCII)


def api(resource):
    command = ["gh", "api", f"repos/CleverRaven/Cataclysm-DDA/{resource}"]
    return json.loads(subprocess.check_output(command, timeout=90))


def resolve(requested, get=api):
    version = requested.strip().removeprefix(PREFIX)
    if version and not STAMP.fullmatch(version):
        raise ValueError("实验版号应为 YYYY-MM-DD-HHMM")
    releases = (
        [get("releases/tags/" + PREFIX + version)] if version else get("releases?per_page=30")
    )
    candidates = [
        r["tag_name"]
        for r in releases
        if not r["draft"]
        and r.get("published_at")
        and r["tag_name"].startswith(PREFIX)
        and STAMP.fullmatch(r["tag_name"][len(PREFIX) :])
        and any(a["name"].startswith("cdda-linux-terminal-only-x64-") for a in r["assets"])
    ]
    if not candidates:
        raise ValueError("未找到已发布且有 Linux 终端包的 CDDA 实验版")
    tag = max(candidates)
    if version and tag != PREFIX + version:
        raise ValueError("版本号与发行标签不符")
    ref = get(f"git/ref/tags/{tag}")["object"]
    if ref["type"] == "tag":
        ref = get("git/tags/" + ref["sha"])["object"]
    if ref["type"] != "commit" or not re.fullmatch("[0-9a-f]{40}", ref["sha"]):
        raise ValueError("无法验证 CDDA 提交")
    return {"version": tag[len(PREFIX) :], "tag": tag, "commit": ref["sha"]}


if __name__ == "__main__":
    selection = resolve(os.environ.get("VERSION", ""))
    lines = "".join(f"{key}={value}\n" for key, value in selection.items())
    print(lines, end="")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
        out.write(lines)
