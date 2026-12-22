"""Run CDDA's own test executable with isolated, real modded worlds."""

import argparse
import json
import os
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from modzh.build import PACKAGE, build
from modzh.catalog import load_rows, match
from modzh.extract import scan
from modzh.files import Error, encode, mod_dirs, source_files
from modzh.game import load_order, metadata, stage


def build_preview(root: Path, version: str):
    """Exercise stage-0 text through the normal draft validator, outside release output."""
    catalogs = []
    with tempfile.TemporaryDirectory() as tmp:
        drafts = Path(tmp)
        for folder in mod_dirs(root, None):
            filename = f"{folder.name}.json"
            catalog = match(scan(folder), load_rows(root / "translations" / filename))
            catalogs.append(catalog)
            rows = [
                {**r, "translation": r["current"]}
                for r in catalog.pending.values()
                if r["stage"] == 0 and r["current"].strip()
            ]
            (drafts / filename).write_bytes(encode(rows))
            print(f"{folder.name}  预览草稿 {len(rows)}")
        build(root, catalogs, pack=True, version=version, drafts=drafts)


def package(root: Path, variant: str) -> dict[str, bytes]:
    if variant in ("chinese", "preview"):
        folder = root / "dist" / ("preview" if variant == "preview" else "")
        archive = folder / f"{PACKAGE}.zip"
        with zipfile.ZipFile(archive) as z:
            return {name: z.read(name) for name in z.namelist() if name.startswith("mods/")}
    return {
        f"mods/{d.name}/{name}": p.read_bytes()
        for d in mod_dirs(root, None)
        for name, p in source_files(d)
    }


def cases(files, selected=""):
    """Use MOD_INFO, not directory order, including transitive dependencies."""
    graph = metadata(files)
    order = load_order(files)
    if any(re.search(r"[,\r\n\x00]", name) for name in order):
        raise Error("游戏 --mods 参数无法表示这个 Mod ID")
    if selected and selected not in graph:
        raise Error(f"找不到 MOD_INFO id {selected!r}，可用值为 {', '.join(graph)}")

    # Only package-specific probes need registration. Unfamiliar mods still get
    # dependency, loadout and world checks with no new configuration.
    probes = Path(__file__).parent / "probes/cnkr_test.cpp"
    registered = set(
        re.findall(r'TEST_CASE\(\s*"(cnkr_[A-Za-z0-9_.+-]+)"', probes.read_text(encoding="utf-8"))
    )

    def gameplay(ids):
        return [f"cnkr_{key}" for key in ids if f"cnkr_{key}" in registered]

    for index, name in enumerate(k for k in order if k in graph):
        if selected and selected != name:
            continue
        required = {name}
        for dep in reversed(order):
            if dep in required:
                required.update(graph.get(dep, []))
        enabled = ["dda"] + [k for k in order if k in required]
        tests = ["cnkr_loaded_mods"]
        if selected:
            tests += ["cnkr_profession_loadouts", *gameplay(enabled)]
        safe = re.sub(r"[^\w.+-]", "_", name)
        yield f"{index:02}-{safe}", enabled, tests
    if not selected:
        tests = [
            "cnkr_loaded_mods",
            "cnkr_profession_loadouts",
            "default_overmap_generation_always_succeeds",
            *gameplay(order),
        ]
        yield "together", ["dda"] + order, tests


def unpack(kit, runtime, version, revision):
    subprocess.run(["sha256sum", "--check", "SHA256SUMS"], cwd=kit, check=True)
    if (kit / "COMMIT").read_text().strip() != revision or (
        kit / "VERSION"
    ).read_text().strip() != f"cdda-experimental-{version}":
        raise Error("测试环境与所选实验版不符")
    subprocess.run(
        ["tar", "--zstd", "-xf", str(kit / "runtime.tar.zst"), "-C", str(runtime)], check=True
    )


def run_world(runtime, files, mods, tests, prefix):
    report = prefix.parent / f"{prefix.name}.xml"
    log = prefix.parent / f"{prefix.name}.log"
    with tempfile.TemporaryDirectory(dir=runtime) as tmp:
        user = Path(tmp)
        stage(user, files)
        command = [
            "./tests/cata_test",
            f"--user-dir={user}/",
            "--mods=" + ",".join(mods),
            "--rng-seed",
            "42",
            "--reporter",
            "junit",
            "--out",
            str(report),
            ",".join(tests),
        ]
        print(f"::group::{prefix.name} · {', '.join(mods)}", flush=True)
        try:
            with log.open("wb") as output:
                result = subprocess.run(
                    command,
                    cwd=runtime,
                    env={**os.environ, "CNKR_MODS": ",".join(mods)},
                    timeout=600,
                    check=False,
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                )
            text = log.read_text(encoding="utf-8", errors="replace")
            print(text[-4800:])
            if not report.is_file():
                raise Error(f"cata_test 未写出结果，退出码 {result.returncode}")
            suite = ET.parse(report)
            failures = suite.findall(".//failure") + suite.findall(".//error")
            for failure in failures[:5]:
                print((failure.text or failure.get("message", ""))[:1000])
            seen = {case.get("name") for case in suite.iter("testcase")}
            missing = [
                test
                for test in tests
                if not any(name and (name == test or name.startswith(test + "/")) for name in seen)
            ]
            if missing:
                raise Error("缺少测试结果 " + ", ".join(missing))
            if result.returncode or failures or "ERROR :" in text or "Game data loaded" not in text:
                raise Error(f"游戏测试未通过，退出码 {result.returncode}，详见 {log.name}")
            print(f"已通过 {len(seen)} 个用例")
        finally:
            print("::endgroup::", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("variant", choices=("original", "chinese", "preview"))
    parser.add_argument("--mod", default="", help="只检查这个 MOD_INFO id 及其依赖")
    args = parser.parse_args()
    root = Path.cwd()
    folder = root / "dist/compatibility"
    folder.mkdir(exist_ok=True, parents=True)
    version = os.environ["VERSION"]
    revision = os.environ["REVISION"]
    if args.variant == "preview":
        build_preview(root, version)
    files = package(root, args.variant)
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        runtime = Path(tmp)
        unpack(root / ".cache/kit", runtime, version, revision)
        for label, mods, tests in cases(files, args.mod.strip()):
            record = {"case": label, "mods": mods, "tests": tests, "passed": False}
            try:
                run_world(runtime, files, mods, tests, folder / label)
                record["passed"] = True
            except (Error, ET.ParseError, subprocess.TimeoutExpired) as exc:
                record["error"] = str(exc)
                print(f"::error::{label} {exc}")
            records.append(record)
    results = {"version": version, "revision": revision, "variant": args.variant, "cases": records}
    (folder / "results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as out:
            print(f"### CDDA {version} · {args.variant}\n", file=out)
            for case in records:
                state = "通过" if case["passed"] else "失败"
                print(f"- {state} \x60{case['case']}\x60 · {', '.join(case['mods'])}", file=out)
    if not records or not all(r["passed"] for r in records):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
