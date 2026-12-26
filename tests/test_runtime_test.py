"""Exercise orchestration and result parsing without running a game."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET


SCRIPT = Path(__file__).resolve().parents[1] / "skills/rimworld-debug/scripts/runtime_test.py"
spec = importlib.util.spec_from_file_location("runtime_test", SCRIPT)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class ProbeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.game = self.root / "game"
        mods = self.game / "Mods"
        mods.mkdir(parents=True)
        (self.game / "RimWorld").touch()
        self.dll = self.root / "fake.dll"
        self.dll.write_bytes(b"fixture")
        self.args = SimpleNamespace(game_dir=self.game, mods_dir=mods, mods_config=self.root / "in.xml",
                                    save=self.root / "input.rws", reports=self.root / "reports",
                                    timeout=10, interventions="fixture")
        self.config = ("<ModsConfigData><version>1.7.5041 rev1065</version><activeMods>"
                       "<li>Ludeon.RimWorld</li></activeMods></ModsConfigData>")
        self.args.mods_config.write_text(self.config)
        self.args.save.write_bytes(b"original")
        self.trace = ("START\t0\tsession\nVERSION\t1\t1.7.5041 rev1065\nPASS\t1\tRimWorld 1.7\n"
                      "MOD\t1\tludeon.rimworld\nMOD\t1\tlocal.moddev.probe\n"
                      "PASS\t1\tmap\nDONE\t1\tsession\n")

    def launch(self):
        return tool.launch(self.args, self.root / "work", "session", self.dll, {})

    def test_temporary_copy_and_cleanup(self):
        def fake(command, *, env, **kwargs):
            data = Path(env["MODDEV_DATA"])
            self.assertIn("-savedatafolder=" + str(data), command)
            self.assertEqual(len(list(self.args.mods_dir.glob("*/Assemblies/*.dll"))), 1)
            doc = ET.parse(data / "Config/ModsConfig.xml")
            self.assertEqual(doc.findall("activeMods/li")[-1].text, tool.PROBE)
            (data / "Saves/Autostart.rws").write_bytes(b"changed copy")
            (data / "Saves/Checkpoint.rws").write_bytes(b"checkpoint")
            (data / "probe.tsv").write_text(self.trace)
            return SimpleNamespace(returncode=0)

        with patch.object(subprocess, "run", side_effect=fake):
            result = self.launch()
        self.assertTrue(result["passed"])
        report = Path(result["report"])
        self.assertFalse(json.loads(report.read_text())["visualVerified"])
        self.assertEqual(report.with_name("Checkpoint.rws").read_bytes(), b"checkpoint")
        self.assertEqual(self.args.save.read_bytes(), b"original")
        self.assertEqual(self.args.mods_config.read_text(), self.config)
        self.assertFalse(list(self.args.mods_dir.iterdir()))

    def test_timeout_preserves_failure_and_cleans_only_probe(self):
        neighbor = self.args.mods_dir / "OtherMod"
        neighbor.mkdir()
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("fixture", 10)):
            result = self.launch()
        self.assertFalse(result["passed"])
        self.assertEqual(list(self.args.mods_dir.iterdir()), [neighbor])
        self.assertIn("timeout", Path(result["report"]).read_text())

    def test_fail_closed(self):
        mods = ["ludeon.rimworld", tool.PROBE]
        for trace, order, code, log in [
            ("", mods, 0, ""), (self.trace[:-8], mods, 0, ""),
            (self.trace.replace("session", "old"), mods, 0, ""),
            (self.trace.replace("PASS", "FAIL"), mods, 0, ""),
            (self.trace, mods[::-1], 0, ""), (self.trace, mods, 1, ""),
            (self.trace, mods, 0, "\x1b[31m ERROR \x1b[0m"),
        ]:
            with self.subTest(trace=trace, order=order, code=code, log=log):
                self.assertFalse(tool.evaluate(trace, "session", order, code, log)["scenarioPassed"])

    def test_invalid_target_and_unsafe_output(self):
        with self.assertRaises(ValueError):
            tool.prepare(self.args, self.root / "x=y", "session")
        self.args.reports = self.game / "Mods"
        with self.assertRaises(ValueError):
            self.launch()
        self.args.mods_config.write_text(self.config.replace("1.7.", "1.6."))
        with self.assertRaises(ValueError):
            tool.prepare(self.args, self.root / "test", "session")

    def test_stale_probe_and_existing_report_are_preserved(self):
        stale = self.args.mods_dir / "ModDevProbe-other"
        stale.mkdir()
        with self.assertRaises(ValueError):
            self.launch()
        self.assertTrue(stale.is_dir())
        stale.rmdir()
        report = self.args.reports / "session"
        report.mkdir(parents=True)
        (report / "result.json").write_text("original")
        with self.assertRaises(FileExistsError):
            self.launch()
        self.assertEqual((report / "result.json").read_text(), "original")
