#!/usr/bin/env python3
"""Tests for home/felipe/agents/install-files.py."""

import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "home/felipe/agents/install-files.py"
spec = importlib.util.spec_from_file_location("install_files", SCRIPT)
install_files = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install_files)


class InstallFilesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        self.home = root / "home"
        self.store = root / "store"
        self.manifest = self.home / ".local/state/agent-files/manifest.json"
        self.home.mkdir()
        (self.store / "demo/scripts").mkdir(parents=True)
        (self.store / "demo/SKILL.md").write_text("one")
        (self.store / "demo/scripts/run.py").write_text("run")
        (self.store / "demo/scripts/run.py").chmod(0o555)
        (self.store / "AGENTS.md").write_text("rules")
        self.sources = {
            "skills/demo": str(self.store / "demo"),
            "AGENTS.md": str(self.store / "AGENTS.md"),
        }
        self.skill = self.home / "skills/demo/SKILL.md"

    def sync(self):
        install_files.sync(self.sources, self.home, self.manifest)

    def test_copies_regular_files_and_keeps_the_executable_bit(self):
        self.sync()
        self.assertEqual(self.skill.read_text(), "one")
        self.assertEqual(self.skill.resolve(), self.skill)
        self.assertFalse(os.access(self.skill, os.X_OK))
        self.assertTrue(os.access(self.home / "skills/demo/scripts/run.py", os.X_OK))
        self.assertEqual((self.home / "AGENTS.md").read_text(), "rules")

    def test_second_run_changes_nothing(self):
        self.sync()
        before = self.skill.stat()
        self.sync()
        after = self.skill.stat()
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))

    def test_updates_managed_files_without_backups(self):
        self.sync()
        (self.store / "demo/SKILL.md").write_text("two")
        self.sync()
        self.assertEqual(self.skill.read_text(), "two")
        self.assertEqual(list(self.home.rglob("*.hm-bak*")), [])

    def test_removes_dropped_files_but_not_foreign_ones(self):
        self.sync()
        (self.home / "skills/other").mkdir()
        (self.home / "skills/other/SKILL.md").write_text("mine")
        (self.home / "skills/demo/scripts/__pycache__").mkdir()
        (self.home / "skills/demo/scripts/__pycache__/run.pyc").touch()
        del self.sources["skills/demo"]
        self.sync()
        self.assertFalse((self.home / "skills/demo").exists())
        self.assertEqual((self.home / "skills/other/SKILL.md").read_text(), "mine")
        self.assertEqual(json.loads(self.manifest.read_text()), ["AGENTS.md"])

    def test_moves_unmanaged_files_aside(self):
        self.skill.parent.mkdir(parents=True)
        self.skill.write_text("mine")
        self.skill.with_name("SKILL.md.hm-bak").write_text("older")
        self.sync()
        self.assertEqual(self.skill.read_text(), "one")
        self.assertEqual(self.skill.with_name("SKILL.md.hm-bak").read_text(), "older")
        self.assertEqual(self.skill.with_name("SKILL.md.hm-bak2").read_text(), "mine")

    def test_refuses_to_write_through_a_symlinked_directory(self):
        elsewhere = self.home / "elsewhere"
        elsewhere.mkdir()
        (self.home / "skills").mkdir()
        (self.home / "skills/demo").symlink_to(elsewhere)
        with self.assertRaises(SystemExit):
            self.sync()
        self.assertEqual(list(elsewhere.iterdir()), [])
        self.assertFalse((self.home / "AGENTS.md").exists())


if __name__ == "__main__":
    unittest.main()
