import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from rebili_sdk.contracts import export_contracts_snapshot
from rebili_sdk.player_hud import CONTROL_TARGETS, valid_control_targets

ROOT = Path(__file__).resolve().parents[1]


class PlayerSceneTest(unittest.TestCase):
    def build(self, src, output):
        cmd = [sys.executable, '-m', 'rebili_sdk', 'theme', 'build', str(src), str(output), '--json']
        p = subprocess.run(cmd, cwd=ROOT, env={**os.environ, 'PYTHONPATH': str(ROOT/'src')},
                           capture_output=True, text=True)
        return p.returncode, json.loads(p.stdout)

    def test_two_shapes_build_with_every_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ['16-player-orbit-scenes', '17-player-minimal-scenes']:
                path = Path(tmp)/(name + '.rebtheme')
                rc, out = self.build(ROOT/'examples'/name, path)
                self.assertEqual(0, rc, out)
                with ZipFile(path) as z:
                    mapping = json.loads(z.read('theme.json'))['layouts']
                    self.assertEqual(CONTROL_TARGETS, set(mapping))
                    for key, rel in mapping.items():
                        self.assertEqual(key, json.loads(z.read(rel))['target'])

    def test_partial_or_unknown_state_rejected(self):
        self.assertTrue(valid_control_targets({'menu.main'}))
        self.assertFalse(valid_control_targets({'player.controls.normal'}))
        self.assertFalse(valid_control_targets(CONTROL_TARGETS | {'player.controls.unknown'}))

    def test_cli_rejects_unsafe_or_incomplete_packages(self):
        def bad_cap(src):
            p = src/'manifest.json'
            d = json.loads(p.read_text()); d['requires'].remove('player.controls_v1')
            p.write_text(json.dumps(d))
        def change(file, fn):
            def run(src):
                p = src/file
                d = json.loads(p.read_text()); fn(d); p.write_text(json.dumps(d))
            return run
        def unsupported(key, node):
            return change(f'layouts/{key}.json', lambda d: d['root']['children'].append(node))
        for mutate in [bad_cap,
                       change('theme.json', lambda d: d['layouts'].pop('player.controls.fullscreen')),
                       change('layouts/normal.json', lambda d: d.update(target='player.hud')),
                       unsupported('locked', {'type': 'button', 'action': '@player/toggle'}),
                       unsupported('locked', {'type': 'seek'}),
                       unsupported('normal', {'type': 'button', 'action': '@player/cast'}),
                       unsupported('normal', {'type': 'button', 'action': '@player/pip'}),
                       unsupported('more', {'type': 'button', 'action': '@player/lock', 'gesture': 'holdRepeat'}),
                       unsupported('normal', {'type': 'text', 'bind': 'player.mediaUrl'})]:
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp)/'project'
                dst = Path(tmp)/'bad.rebtheme'
                shutil.copytree(ROOT/'examples'/'17-player-minimal-scenes', src)
                mutate(src)
                self.assertNotEqual(0, self.build(src, dst)[0])
                self.assertFalse(dst.exists())

    def test_contract_export_does_not_invent_media_actions(self):
        schema = export_contracts_snapshot()['playerControls']
        self.assertEqual(sorted(CONTROL_TARGETS), schema['targets'])
        self.assertTrue(schema['lockedReadOnly'])
        self.assertNotIn('@player/cast', schema['actions'])
        self.assertNotIn('@player/pip', schema['actions'])
