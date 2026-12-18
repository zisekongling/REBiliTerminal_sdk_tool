from __future__ import annotations

import contextlib
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from rebili_sdk.cli import main
from rebili_sdk.contracts import export_contracts_snapshot
from rebili_sdk.list_surface import PAGES as LISTS
from rebili_sdk.native_frame import CAPABILITY, DOCKABLE, PAGES, PREFIX, validate_native_frame

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "native-page-frame"


def cli(*args):
    output = StringIO()
    with contextlib.redirect_stdout(output):
        status = main(list(map(str, args)) + ["--json"])
    return status, json.loads(output.getvalue())


def doc(page, reverse=False):
    slots = ("body", "header") if reverse else ("header", "body")
    return {"dslVersion": 2, "target": PREFIX + page, "root": {"type": "column",
            "children": [{"type": "slot", "slot": x} for x in slots]}}


class NativeFrameTest(unittest.TestCase):
    def test_machine_readable_public_inventory(self):
        inv = export_contracts_snapshot()["nativeFrame"]
        self.assertEqual(len(PAGES), 24)
        self.assertEqual(len(LISTS), 9)
        self.assertEqual({s["id"] for s in inv["pages"]}, set(PAGES))
        self.assertEqual({s["id"] for s in inv["pages"] if s["bottomHeader"]}, set(DOCKABLE))
        self.assertNotIn("ext.example.catalog", PAGES)
        self.assertEqual(inv["syntheticProvider"], "ext.example.catalog")

    def test_precise_registration_and_docking(self):
        for page in (*PAGES, "ext.example.catalog"):
            for reverse in (False, True):
                data = doc(page, reverse)
                self.assertEqual(bool(validate_native_frame(data, data["target"], [CAPABILITY])),
                                 reverse and page not in DOCKABLE, page)
        for page in ("message.private", "disguise.calculator", "ext.X.catalog", "ext.a.b.c", "ext.a.", "*"):
            data = doc(page)
            self.assertTrue(validate_native_frame(data, data["target"], [CAPABILITY]), page)

    def test_reject_misroute_missing_required_capability_and_unsafe_options(self):
        source = doc("search.main")
        self.assertTrue(validate_native_frame(source, source["target"], []))
        self.assertTrue(validate_native_frame(source, PREFIX + "video.detail", [CAPABILITY]))
        self.assertTrue(validate_native_frame(source, "page.default", [CAPABILITY]))
        for node, key, value in [("root", "bg", "$transparent"), ("root","paddingHDp",True),
                ("root", "paddingHDp", float("nan")), ("root","onTap","@action/back"),
                (0, "minHeightDp", 8), (0, "gravity", "bottom"), (0,"slot","body"), (0,"text","override"),
                (1,"bind","message.body"), (1,"width",0)]:
            data = deepcopy(source)
            target = data["root"] if node == "root" else data["root"]["children"][node]
            target[key] = value
            self.assertTrue(validate_native_frame(data, source["target"], [CAPABILITY]), (key,value))

    def test_cli_package_and_provider_presence_are_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "frame.rebtheme"
            svg = Path(tmp) / "shape.svg"
            self.assertEqual(cli("theme", "build", EXAMPLE, package)[0], 0)
            self.assertEqual(cli("theme", "validate", package)[0], 0)
            for page, args, fallback, edge in [
                ("video.detail", [], False, "bottom"), ("downloads.list", [], False, "top"),
                ("ext.example.catalog", [], True, "top"), ("ext.example.catalog", ["--provider-present"], False, "top"),
                ("home.ranking", [], True, "top"),
            ]:
                status, result = cli("theme", "frame-preview", package, svg, "--page", page, *args)
                self.assertEqual(status, 0, result)
                self.assertEqual(result["nativeFallback"], fallback)
                self.assertEqual(result["headerEdge"], edge)
                self.assertEqual(result["source"], "synthetic-only")
                self.assertEqual(ET.parse(svg).getroot().tag, "{http://www.w3.org/2000/svg}svg")
                self.assertNotIn("http://www.w3.org/1999/xlink", svg.read_text())
            status, result = cli("theme", "frame-preview", package, svg, "--page", "disguise.calculator")
            self.assertNotEqual(status, 0)
            self.assertFalse(result["ok"])
