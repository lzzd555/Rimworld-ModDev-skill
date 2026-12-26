"""Build a local 1.7 probe, or explicitly run one scenario on a private save copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET

TEMPLATES = Path(__file__).resolve().with_name("runtime-test")
PROBE = "local.moddev.probe"


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build(args, work, session):
    src = work / "src"
    refs = src / "refs"
    refs.mkdir(parents=True)
    for name in ("Probe.csproj", "Probe.cs"):
        shutil.copyfile(TEMPLATES / name, src / name)
    shutil.copyfile(args.scenario, src / "Scenario.cs")
    (src / "Session.cs").write_text(
        'namespace ModDevTest; internal static class Session {internal const string Id = "'
        + session + '";}', encoding="utf-8")
    for path in [args.game_dir / "Assembly-CSharp.dll", args.game_dir / "UnityStubs.dll", *args.reference]:
        if path.suffix.lower() != ".dll" or (refs / path.name).exists():
            raise ValueError(f"Expected a unique .dll reference: {path}")
        shutil.copyfile(path, refs / path.name)
    result = subprocess.run(
        ["dotnet", "build", "Probe.csproj", "-c", "Release", "--nologo",
         "-p:ImportDirectoryBuildProps=false", "-p:ImportDirectoryBuildTargets=false"],
        cwd=src, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    if result.returncode:
        raise ValueError(result.stdout.decode(errors="replace")[-4000:])
    dll = src / "bin/Release/net10.0/ModDevTestProbe.dll"
    return dll, dict(probe=sha(dll), scenario=sha(src / "Scenario.cs"),
                     references={p.name: sha(p) for p in refs.iterdir()})


def prepare(args, data, session):
    # 1.7 splits each command line token on every '=' and ignores more than two fields.
    if "=" in str(data):
        raise ValueError("Use a temporary folder without '=' to preserve save isolation")
    config = ET.parse(args.mods_config)
    active = config.find("activeMods")
    if active is None or not config.findtext("version", "").startswith("1.7."):
        raise ValueError("Supply a 1.7 ModsConfig.xml with activeMods")
    mods = [(node.text or "").strip().lower() for node in active.findall("li")]
    if "ludeon.rimworld" not in mods or PROBE in mods or "" in mods or len(set(mods)) != len(mods):
        raise ValueError("Expected Core, unique mod IDs and no test probe in input")
    if args.save.suffix.lower() != ".rws" or not args.save.is_file():
        raise ValueError("Supply a .rws test save")
    (data / "Config").mkdir(parents=True)
    (data / "Saves").mkdir()
    (data / "session").write_text(session, encoding="ascii")
    (data / "mods.list").write_text("\n".join([*mods, PROBE]), encoding="utf-8")
    ET.SubElement(active, "li").text = PROBE
    config.write(data / "Config/ModsConfig.xml", encoding="utf-8", xml_declaration=True)
    (data / "Config/Prefs.xml").write_text(
        "<PrefsData><devMode>True</devMode><volumeMaster>0</volumeMaster>"
        "<runInBackground>True</runInBackground><fullscreen>False</fullscreen></PrefsData>",
        encoding="utf-8")
    shutil.copyfile(args.save, data / "Saves/Autostart.rws")
    return [*mods, PROBE]


def evaluate(trace, session, requested, exit_code, log):
    events = []
    errors = []
    for line in trace.splitlines():
        parts = line.split("\t", 2)
        if (len(parts) != 3 or not re.fullmatch(r"[0-9]{1,12}", parts[1])
                or parts[0] not in {"START", "VERSION", "MOD", "FAIL", "PASS", "DONE"}):
            errors.append("malformed trace")
            continue
        kind, tick, value = parts
        events.append(dict(event=kind, tick=int(tick), value=value))

    def values(kind):
        return [e["value"] for e in events if e["event"] == kind]

    if (values("START") != [session] or values("DONE") != [session] or
            events[0]["event"] != "START" or events[-1]["event"] != "DONE"):
        errors.append("missing or mismatched session markers")
    if len(values("VERSION")) != 1 or not values("VERSION")[0].startswith("1.7."):
        errors.append("unverified game version")
    if [i.lower() for i in values("MOD")] != requested:
        errors.append("actual mod list or order differs")
    if values("FAIL") or values("PASS")[:1] != ["RimWorld 1.7"] or len(values("PASS")) < 2:
        errors.append("failed or missing scenario assertions")
    if exit_code != 0:
        errors.append(f"process exit: {exit_code}")
    stripped = re.sub(r"\x1b\[[0-9;]*m", "", log)
    log_errors = [line for line in stripped.splitlines() if re.search(r"\b(ERROR|FATAL)\b", line)]
    if log_errors:
        errors.append("inspect process log errors")
    return dict(events=events, errors=errors, logErrorCount=len(log_errors),
                scenarioPassed=not errors, visualVerified=False)


def launch(args, work, session, dll, hashes):
    game = args.game_dir.resolve()
    exe = next((game / name for name in ("RimWorld", "RimWorldWin64.exe", "RimWorld.exe")
                if (game / name).is_file()), None)
    mods = args.mods_dir.resolve()
    install = game.parents[2] if game.parts[-2:] == ("Contents", "MacOS") and len(game.parents) >= 3 else game
    if not exe or mods.name.lower() != "mods" or not mods.is_dir() or mods.parent != install:
        raise ValueError("Expected game executable and corresponding existing Mods directory")
    if any(mods.glob("ModDevProbe-*")):
        raise ValueError("Existing probe deployment. Check for another test or stale directory first")
    reports = args.reports.resolve()
    for parent in (reports, *reports.parents):
        if (parent in (game, mods.parent) or parent.name.lower() in {"saves", "config", "mods"} or
                (parent / "About/About.xml").exists() or (parent / "Config/ModsConfig.xml").exists()):
            raise ValueError("Store reports outside game, mod and save directories")
    data = work / "data"
    requested = prepare(args, data, session)
    report = reports / session
    report.mkdir(parents=True, exist_ok=False)
    metadata = dict(session=session, requested=requested, level="T3", hashes=hashes,
                    save=sha(data / "Saves/Autostart.rws"), interventions=args.interventions,
                    scenarioPassed=False, visualVerified=False)
    output = report / "result.json"
    output.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    log = report / "process.log"
    exit_code = None
    # Both directories are exclusively owned and scoped to this invocation.
    with tempfile.TemporaryDirectory(prefix="ModDevProbe-", dir=mods) as directory:
        probe = Path(directory)
        (probe / "About").mkdir()
        (probe / "Assemblies").mkdir()
        shutil.copyfile(TEMPLATES / "About.xml", probe / "About/About.xml")
        shutil.copyfile(dll, probe / "Assemblies" / dll.name)
        with log.open("xb") as stream:
            try:
                exit_code = subprocess.run(
                    [str(exe), f"-savedatafolder={data}"], cwd=game, timeout=args.timeout,
                    env={**os.environ, "MODDEV_DATA": str(data)}, stdout=stream,
                    stderr=subprocess.STDOUT).returncode
            except subprocess.TimeoutExpired:
                exit_code = "timeout"
    trace_file = data / "probe.tsv"
    trace = trace_file.read_text(encoding="utf-8", errors="replace") if trace_file.is_file() else ""
    metadata.update(evaluate(trace, session, requested, exit_code, log.read_text(errors="replace")))
    checkpoint = data / "Saves/Checkpoint.rws"
    if checkpoint.is_file() and not checkpoint.is_symlink() and checkpoint.resolve().is_relative_to(data):
        shutil.copyfile(checkpoint, report / checkpoint.name)
        metadata["checkpoint"] = sha(report / checkpoint.name)
    output.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return dict(report=str(output), passed=metadata["scenarioPassed"], errors=metadata["errors"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", "run"))
    parser.add_argument("--game-dir", type=Path, required=True)
    parser.add_argument("--reference", type=Path, action="append", default=[])
    parser.add_argument("--scenario", type=Path, default=TEMPLATES / "Scenario.cs")
    parser.add_argument("--mods-dir", type=Path)
    parser.add_argument("--mods-config", type=Path)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--reports", type=Path)
    parser.add_argument("--interventions", help="List shortcuts taken by a custom scenario, or 'none'")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)
    if args.command == "run":
        if not all((args.mods_dir, args.mods_config, args.save, args.reports)) or args.timeout < 1:
            parser.error("run requires --mods-dir --mods-config --save --reports and a positive timeout")
        if args.scenario != TEMPLATES / "Scenario.cs" and not args.interventions:
            parser.error("custom run requires --interventions")
    try:
        session = uuid.uuid4().hex
        with tempfile.TemporaryDirectory(prefix="moddev-") as temp:
            work = Path(temp).resolve()
            dll, hashes = build(args, work, session)
            result = (launch(args, work, session, dll, hashes) if args.command == "run"
                      else dict(compiled=True, hashes=hashes, gameRun=False))
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("passed", True) else 1
    except (OSError, ValueError, ET.ParseError, subprocess.TimeoutExpired) as exc:
        print(json.dumps(dict(error=str(exc)), ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
