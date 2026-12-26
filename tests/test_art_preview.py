"""Run the local review generator against the original multi-direction fixture."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "skills/rimworld-art/scripts/preview.py"
FIXTURE = ROOT / "tests/fixtures/art/apparel-multidirection.json"


class PreviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.manifest = folder / "input.json"
        self.output = folder / "review.html"
        self.fixture = f = json.loads(FIXTURE.read_text(encoding="utf-8"))
        for name, asset in f["assets"].items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(base64.b64decode(asset["png_base64"]))
        views = {}
        for direction, sample in f["directions"].items():
            cfg = f["renderer"][direction]
            scale = cfg["scale"]
            x, y = (base*(1-scale) + worn + node for base, worn, node in
                    zip(f["template"]["origin"], cfg["worn_offset"], cfg["node_offset"]))
            layers = {
                "apparel": dict(name="甲", png=sample["export"], group="new",
                                sha256=sample["preview"]["apparel"]["sha256"],
                                matrix=[scale, 0, 0, scale, x, y]),
                "body": dict(name="身", png=sample["body"], matrix=[1, 0, 0, 1, 0, 0]),
            }
            views[direction] = [layers[k] for k in sorted(layers, key=cfg["layer_rank"].get)]
        self.review = dict(size=f["template"]["canvas"], directions=list(views), variants=[
            dict(name="试穿", views=views, evidence="</script><script>throw 1</script>",
                 orbit=[row[0]["png"] for row in views.values()]),
            dict(name="备用", views=views, evidence="test"),
        ])

    def run_cli(self):
        self.manifest.write_text(json.dumps(self.review), encoding="utf-8")
        return subprocess.run([sys.executable, str(GENERATOR), str(self.manifest),
                               "--out", str(self.output)], capture_output=True, text=True)

    def test_embeds_source_once_and_does_not_overwrite(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        html = self.output.read_text(encoding="utf-8")
        for asset in self.fixture["assets"].values():
            self.assertEqual(html.count(asset["png_base64"]), 1)
            self.assertIn(asset["sha256"], html)
        self.assertNotIn("<script>throw", html)
        self.assertNotIn(str(self.manifest.parent), html)
        self.assertNotEqual(self.run_cli().returncode, 0)
        self.assertEqual(self.output.read_text(encoding="utf-8"), html)

    def test_rejects_missing_views_untrusted_paths_and_stale_evidence(self):
        layer = self.review["variants"][0]["views"]["south"][1]
        for key, value in [("png", str(FIXTURE)), ("sha256", "bad"), ("matrix", [0]*6)]:
            original, layer[key] = layer[key], value
            self.assertEqual(self.run_cli().returncode, 2)
            layer[key] = original
        self.review["directions"].append("west")
        self.assertEqual(self.run_cli().returncode, 2)
        self.assertFalse(self.output.exists())

    @unittest.skipUnless(sync_playwright, "optional Playwright browser test")
    def test_composites_in_browser(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        with sync_playwright() as api:
            if not Path(api.chromium.executable_path).exists():
                self.skipTest("Chromium not installed")
            browser = api.chromium.launch(executable_path=api.chromium.executable_path)
            page = browser.new_page(offline=True)
            page.set_default_timeout(5000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(self.output.as_uri())
            page.wait_for_selector("canvas")
            pixels = page.locator("canvas").evaluate_all(
                "nodes=>nodes.map(n=>[...n.getContext('2d').getImageData(0,0,8,8).data])")
            expected = [[x for row in scene["expected_preview"]["rows"] for token in row
                         for x in self.fixture["palette"][token]]
                        for scene in self.fixture["directions"].values()]
            self.assertEqual(pixels, expected)
            page.select_option("#direction", index=1)
            page.wait_for_function("document.querySelectorAll('canvas').length===1")
            page.get_by_label("新版 · 甲", exact=True).uncheck()
            page.wait_for_function("document.querySelector('canvas').getContext('2d').getImageData(3,4,1,1).data[0]===30")
            page.locator("#orbit summary").click()
            first = page.get_attribute("#frame", "src")
            page.locator("#angle").press("ArrowRight")
            self.assertNotEqual(first, page.get_attribute("#frame", "src"))
            page.select_option("#variant", index=1)
            self.assertFalse(page.is_visible("#orbit"))
            self.assertEqual(errors, [])
            browser.close()
