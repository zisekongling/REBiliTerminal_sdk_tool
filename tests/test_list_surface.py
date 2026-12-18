import copy
import json
import tempfile
import unittest
from pathlib import Path
from rebili_sdk.list_surface import CAPABILITY, validate_list_surface

ROOT = Path(__file__).resolve().parents[1] / "examples" / "list-page-surface"


class ListSurfaceTest(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((ROOT / "layouts/history.json").read_text())
        self.target = self.doc["target"]

    def test_five_page_examples(self):
        for f in (ROOT / "layouts").glob("*.json"):
            doc = json.loads(f.read_text())
            self.assertEqual([], validate_list_surface(doc, doc["target"], [CAPABILITY]))

    def test_reject_misrouting_missing_capability(self):
        for name, caps in [("user.history", [CAPABILITY]), (self.target, []),
                           ("list.surface.disguise.calculator", [CAPABILITY])]:
            self.assertTrue(validate_list_surface(self.doc, name, caps))

    def test_explicit_extension_and_unknown_core(self):
        self.doc["target"] = "list.surface.ext.example.shelf"
        self.assertEqual([], validate_list_surface(self.doc, self.doc["target"], [CAPABILITY]))
        for name in ["ext..x", "ext.Example.shelf", "ext.provider.", "ext.a.b.c", "player.main"]:
            self.doc["target"] = "list.surface." + name
            self.assertTrue(validate_list_surface(self.doc, self.doc["target"], [CAPABILITY]))

    def test_structural_contract(self):
        for mut in [lambda r: r["children"].pop(), lambda r: r["children"].append({}),
                    lambda r: r["children"][0].update(slot="body"),
                    lambda r: r.update(action="@action/back"), lambda r: r.update(paddingDp=True),
                    lambda r: r.update(bg="#00000000"), lambda r: r.update(type="stack"),
                    lambda r: r["children"][1]["children"][0].update(bold="true"),
                    lambda r: r["children"][1]["children"][0].update(textSizeSp=100),
                    lambda r: r["children"][1]["children"][0].update(slot="empty")]:
            d = copy.deepcopy(self.doc)
            mut(d["root"])
            self.assertTrue(validate_list_surface(d, self.target, [CAPABILITY]))

    def test_cli_build_and_inspect(self):
        import zipfile
        from rebili_sdk.cli import main
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "list.rebtheme"
            self.assertEqual(0, main(["theme", "build", str(ROOT), str(out), "--json"]))
            self.assertEqual(0, main(["theme", "validate", str(out), "--json"]))
            with zipfile.ZipFile(out) as z:
                self.assertEqual(5, sum(p.startswith("layouts/") for p in z.namelist()))
