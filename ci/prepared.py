"""Select an existing verified CDDA kit for compatibility checks."""

import json
import os
import re
import subprocess
from pathlib import Path

from ci.experimental import PREFIX, STAMP, resolve

# Match the key written by prepare.yml after the vanilla world check.
KIT = "cdda-ubuntu24-x64-"
KEY = re.compile(rf"{KIT}({STAMP.pattern})-([0-9a-f]{{40}})-([0-9a-f]{{64}})", re.ASCII)


def list_caches(repository):
    endpoint = f"repos/{repository}/actions/caches?key={KIT}&per_page=100"
    command = ["gh", "api", "--paginate", "--slurp", endpoint]
    pages = json.loads(subprocess.check_output(command, timeout=90))
    return (cache for page in pages for cache in page["actions_caches"])


def select(caches, requested, refs, fingerprint):
    requested = requested.strip()
    version = requested.removeprefix(PREFIX)
    if requested and not STAMP.fullmatch(version):
        raise ValueError("实验版号应为 YYYY-MM-DD-HHMM")
    if not re.fullmatch("[0-9a-f]{64}", fingerprint):
        raise ValueError("无法确定当前测试代码的哈希值")

    available = {}
    for cache in caches:
        match = KEY.fullmatch(cache["key"])
        if cache["ref"] in refs and match:
            stamp, commit, kit_hash = match.groups()
            if kit_hash == fingerprint:
                available.setdefault(stamp, {})[commit] = cache["key"]
    if not version and available:
        version = max(available)
    if version not in available:
        target = f"CDDA {version}" if version else "CDDA"
        raise ValueError(
            f"当前分支及默认分支没有与测试代码匹配的 {target} 环境。"
            "请选用已准备好的版本。日常检查不会编译 CDDA。"
        )

    # Verify only this cached tag. Never resolve an empty request to the latest upstream release.
    commit = resolve(version)["commit"]
    if commit not in available[version]:
        raise ValueError(f"缓存中的 CDDA {version} 与官方发布提交不符")
    return {"version": version, "commit": commit, "key": available[version][commit]}


if __name__ == "__main__":
    refs = {os.environ["GITHUB_REF"], "refs/heads/" + os.environ["DEFAULT_BRANCH"]}
    try:
        kit = select(
            list_caches(os.environ["GITHUB_REPOSITORY"]),
            os.environ["VERSION"],
            refs,
            os.environ["KIT_HASH"],
        )
    except ValueError as error:
        raise SystemExit(f"::error::{error}") from error
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
        for key, value in kit.items():
            print(f"{key}={value}", file=out)
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        print(f"选用已验证的 CDDA {kit['version']}，提交 {kit['commit']}。", file=summary)
