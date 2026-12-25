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

from modzh import smiler_lights
from modzh.build import PACKAGE
from modzh.files import Error, atomic_write, mod_dirs, source_files
from modzh.game import load_order, metadata, stage

# Only the known typography diagnostics are advisory. The same reader also
# reports replacement characters, which can mean that text was corrupted.
_STYLE_ERROR = re.compile(
    r"^\d\d:\d\d:\d\d\.\d+ ERROR : src/text_style_check_reader\.cpp:\d+ \[.*\] \(json-error\)\n"
    r"Json error: file (.+), at line [\d,]+, character [\d,]+:\n"
    r"(?:(?:insufficient|excessive) spaces at this location\.  \d+ required, but (?:only )?\d+ found"
    r"|unnecessary spaces (?:before this location|at end of (?:string|line))"
    r"|undesired spaces after a punctuation that starts a (?:string|line)"
    r"|(?:single|double) quote preferred over (?:left|right) (?:single|double) quote"
    r"|ellipsis preferred over three dots|new line preferred over carriage return)\.\n"
    r"    Suggested fix: (?:insert|remove|replace) ",
    re.MULTILINE,
)
_INIT_FAILURE = " INFO : Treating result as failure due to error logged during initialization."


def mod_style_warnings(text, user, files, returncode, suite):
    """Return a count only when all logged errors are advisory."""
    # cata_test exits 1 even when all tests passed if loading logged errors.
    # Require that exact reason, a successful load and a clean test run.
    if returncode and (returncode != 1 or not text.rstrip().endswith(_INIT_FAILURE)):
        return 0
    loading, loaded, _ = text.partition(" INFO : Game data loaded")
    if not loaded or "left for inspection." in text or suite.find(".//skipped") is not None:
        return 0
    if any(c.get("status") != "run" for c in suite.iter("testcase")):
        return 0
    suites = list(suite.iter("testsuite"))
    if not suites or any(s.get("errors") != "0" or s.get("failures") != "0" for s in suites):
        return 0
    # CDDA may omit the leading slash of the temporary user directory.
    prefix = user.as_posix().lstrip("/") + "/"
    # CI enables ANSI colors in JSON diagnostics. Keep the original log intact.
    loading = re.sub(r"\x1b\[[\d;]*m", "", loading)
    count = 0
    for diagnostic in _STYLE_ERROR.finditer(loading):
        path = diagnostic[1].lstrip("/")
        if path.startswith(prefix) and path[len(prefix) :] in files:
            count += 1
    return count if count == text.count("ERROR :") else 0


def package(root: Path, variant: str) -> dict[str, bytes]:
    if variant == "chinese":
        archive = root / "dist" / f"{PACKAGE}.zip"
        with zipfile.ZipFile(archive) as z:
            return {name: z.read(name) for name in z.namelist() if name.startswith("mods/")}
    if variant != "original":
        raise Error(f"未知的兼容性测试版本 {variant}")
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
            if not report.is_file() or not report.stat().st_size:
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
            # Catch can capture runtime errors only in JUnit, even when the
            # assertions passed and cata_test exited successfully.
            if any("ERROR :" in message for message in suite.getroot().itertext()):
                raise Error(f"游戏测试报告中有运行时错误，详见 {report.name}")
            reported_error = result.returncode != 0 or "ERROR :" in text
            warnings = (
                mod_style_warnings(text, user, files, result.returncode, suite)
                if reported_error
                else 0
            )
            if failures or "Game data loaded" not in text or (reported_error and not warnings):
                raise Error(f"游戏测试未通过，退出码 {result.returncode}，详见 {log.name}")
            if warnings:
                print(f"::warning::{prefix.name} · Mod 文本排版提示 {warnings} 条，详见 {log.name}")
            print(f"已通过 {len(seen)} 个用例")
            return warnings
        finally:
            print("::endgroup::", flush=True)


def refresh_lights(root, runtime, folder, *, for_release=False):
    """Create a version-specific input. Only release staging updates its checkout."""
    target = root / smiler_lights.SOURCE
    try:
        previous = target.read_bytes()
        generated, changes = smiler_lights.generate(root, runtime / "data", previous)
        if generated != previous:
            atomic_write(folder / target.name, generated)
            if for_release:
                atomic_write(target, generated)
    except (Error, OSError) as exc:
        message = str(exc).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::error::笑魇强光清单生成失败，已保留旧文件。{message}")
        raise
    count = len(json.loads(generated)[0]["//"]["sources"])
    message = f"笑魇强光清单共 {count} 项，"
    if generated == previous:
        message += "与仓库一致"
    else:
        message += f"已按所选版本更新。见运行产物 {target.name}"
    print(message)
    for change in changes:
        print(f"  {change}")
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as out:
            print(f"### {message}\n", file=out)
            for change in changes:
                print(f"- `{change}`", file=out)
    return generated


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("variant", choices=("original", "chinese", "refresh-lights"))
    parser.add_argument("--mod", default="", help="只检查这个 MOD_INFO id 及其依赖")
    args = parser.parse_args()
    root = Path.cwd()
    folder = root / "dist/compatibility"
    folder.mkdir(exist_ok=True, parents=True)
    version = os.environ["VERSION"]
    revision = os.environ["REVISION"]
    selected = args.mod.strip()
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        runtime = Path(tmp)
        unpack(root / ".cache/kit", runtime, version, revision)
        if args.variant == "refresh-lights":
            refresh_lights(root, runtime, folder, for_release=True)
            return
        files = package(root, args.variant)
        if args.variant == "original" and selected in ("", smiler_lights.MOD):
            files[smiler_lights.SOURCE] = refresh_lights(root, runtime, folder)
        for label, mods, tests in cases(files, selected):
            record = {"case": label, "mods": mods, "tests": tests, "passed": False}
            try:
                record["text_style_warnings"] = run_world(
                    runtime, files, mods, tests, folder / label
                )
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
                if count := case.get("text_style_warnings"):
                    state += f"（Mod 排版提示 {count} 条）"
                print(f"- {state} \x60{case['case']}\x60 · {', '.join(case['mods'])}", file=out)
    if not records or not all(r["passed"] for r in records):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
