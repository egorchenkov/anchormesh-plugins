"""Offline integration test. Supply the path to a trusted AnchorMesh checkout."""
import copy
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if len(sys.argv) != 2:
    sys.exit("Usage: python3 -IB tests/check.py PATH_TO_ANCHORMESH")
CORE = Path(sys.argv.pop()).resolve()
sys.path.insert(0, str(CORE / "lib"))
import anchor_core as core  # noqa: E402

EYE = runpy.run_path(str(CORE / "node" / "anchor-eye"))
SITE = core.load_site(str(ROOT))
EXAMPLE = json.loads((ROOT / "examples/checks.json").read_text())
BASE = json.loads((CORE / "examples/node.example.json").read_text())
ROW = dict(BASE, **EXAMPLE)
ROW["plugins"] = BASE["plugins"] + EXAMPLE["plugins"]
PLUGINS = core.resolve_plugins(ROW, site=SITE)
core.setup_locale(SITE, PLUGINS)
MODULES = {p["name"]: p["_mod"] for p in PLUGINS}
CHECKS = {p: MODULES[p].eye_checks(ROW, []) for p in EXAMPLE["plugins"]}


class TestExtensions(unittest.TestCase):
    def test_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "node.json"
            path.write_text(json.dumps(ROW))
            cmd = [sys.executable, "-IB", str(CORE / "bin/provision-anchor"),
                   "check", "--node", str(path), "--site", str(ROOT)]
            result = subprocess.run(cmd, capture_output=True, timeout=30, text=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            for name in EXAMPLE["plugins"]:
                self.assertIn(name, result.stdout)

    def test_independent(self):
        for name in EXAMPLE["plugins"]:
            namespace = name.replace("-", "_")
            row = dict(BASE, plugins=BASE["plugins"] + [name], **{namespace: ROW[namespace]})
            loaded = core.resolve_plugins(row, site=SITE)
            self.assertEqual(core.validate(row, plugins=loaded), [])
            checks = core.eye_checks(row, "", loaded)
            self.assertEqual([c for c in checks if c["group"] == name], CHECKS[name])

    def test_render(self):
        # Stand-ins only. Nothing is installed and no check contacts a host.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            out = root / "bundle"
            dummy = root / "stand-in"
            dummy.write_text("test only\n")
            with patch.object(core, "artifact", return_value=str(dummy)), \
                    patch.object(core, "secret", return_value="x" * 32):
                core.render(ROW, temp, temp, PLUGINS, str(out), str(dummy))
            manifest = [s.split("\t") for s in (out / "manifest.tsv").read_text().splitlines()
                        if s and not s.startswith("#")]
            contents = {r[2]: out / r[1] for r in manifest}
            checks = json.loads(contents["/etc/anchor-core/eye.json"].read_text())["checks"]
            self.assertEqual(checks[-4:], sum(CHECKS.values(), []))
            self.assertEqual(len({EYE["gatus_key"](c["group"], c["name"]) for c in checks}),
                             len(checks))
            board = next(p.read_text() for k, p in contents.items()
                         if "gatus" in k and k.endswith((".yaml", ".yml")))
            for check in checks[-4:]:
                pair = 'name: "{}"\n    group: "{}"'.format(check["name"], check["group"])
                self.assertIn(pair, board)

    def test_reject_invalid_settings(self):
        for key in ("unit_watch", "dns_check", "backup_age"):
            for value in [None, [], {}, {"../bad": next(iter(ROW[key].values()))}]:
                with self.subTest(key=key, value=value):
                    self.assertTrue(core.validate(dict(ROW, **{key: value}), plugins=PLUGINS))
        for key, cases in {
            "unit_watch": ["--help", "*.timer", "foo.service\n", "a;id.service", "b", 0, "foo@.service"],
            "backup_age": [{"max_hours": h} for h in (True, 0, -1, "3", 1.5, 8761)],
            "dns_check": [{"host": "a.example", "expected": v}
                          for v in ([], ["bad"], ["::1", "::1"], [1], ["fe80::1%lo"])]
                         + [{"host": h, "expected": ["::1"]} for h in
                            ("x", "127.0.0.1", "-a.example", "a..example", "x\n.example", "a;.example")],
        }.items():
            for value in cases:
                with self.subTest(key=key, value=value):
                    self.assertTrue(core.validate(dict(ROW, **{key: {"test": value}}), plugins=PLUGINS))

    def test_dns(self):
        mod = MODULES["dns-check"]
        entry = {"host": "a.example.org", "expected": ["192.0.2.1", "2001:db8::1"]}
        node = {"dns_check": {"one": entry}}
        self.assertEqual(mod.validate(node, None), [])
        argv = mod.eye_checks(node, [])[0]["argv"]
        self.assertEqual(argv[5], "a.example.org.")
        def resolve(host, port, family, kind):
            self.assertEqual(host, argv[5])
            addr = "192.0.2.1" if family == socket.AF_INET else "2001:db8::1"
            return [(family, kind, 0, "", (addr, 0))] * 2

        with patch.object(sys, "argv", argv[3:4] + argv[5:]):
            with patch.object(socket, "getaddrinfo", side_effect=resolve):
                exec(argv[4], {})
            for wrong in ([], [(0, 0, 0, "", ("192.0.2.99", 0))]):
                with patch.object(socket, "getaddrinfo", return_value=wrong), self.assertRaises(SystemExit):
                    exec(argv[4], {})
            with patch.object(socket, "getaddrinfo", side_effect=socket.gaierror), self.assertRaises(SystemExit):
                exec(argv[4], {})

    def test_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            check = copy.deepcopy(CHECKS["backup-age"][0])
            self.assertEqual(check["argv"][-2], "/var/lib/backup-status/daily.ok")
            path = Path(temp) / "daily.ok"
            check["argv"][-2] = str(path)
            def verify(expected):
                (_, ok, message), = EYE["run_checks"]([check])
                self.assertEqual(ok, expected, message)
                self.assertNotIn(temp, message)
            verify(False)
            path.touch()
            verify(True)
            for offset in (60, -31 * 3600):
                os.utime(path, (time.time(), time.time() + offset))
                verify(False)
            path.unlink()
            target = Path(temp) / "target"
            target.touch()
            path.symlink_to(target)
            verify(False)

    def test_unit(self):
        for check in CHECKS["unit-watch"]:
            for output, expected in [("active", True), ("inactive", False), ("failed", False)]:
                with patch.dict(EYE["c_systemd"].__globals__, {"sh": lambda args: (0, output)}):
                    self.assertEqual(EYE["run_checks"]([check])[0][1], expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
