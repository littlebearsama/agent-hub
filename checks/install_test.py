"""Offline guardrails for the entry point. Never access a real user's service or Git config."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='agenthub install ')
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.home = self.base / 'home'
        self.bin = self.home / '.local/bin'
        self.bin.mkdir(parents=True)
        self.skill = self.home / '.agents/skills/agenthub-setup'
        self.env = dict(HOME=str(self.home), PATH='/usr/bin:/bin', LANG='C.UTF-8')
        self.tool('systemctl', 'test "$2" = show-environment')
        self.tool('ss', 'exit 0')

    def tool(self, name, body):
        path = self.bin / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o700)

    def install(self, *args, fail=False):
        result = subprocess.run(['bash', ROOT / 'install.sh', *args], env=self.env,
                                cwd=self.base, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode != 0, fail, result.stderr or result.stdout)
        return result.stdout + result.stderr

    def test_skill_only_is_repeatable(self):
        self.install('--skill-only')
        self.install('--skill-only')
        self.assertEqual(self.skill.resolve(), ROOT / 'skills/agenthub-setup')
        self.assertFalse((self.home / '.openclaw-agenthub').exists())

    def test_existing_skill_preserved(self):
        self.skill.mkdir(parents=True)
        (self.skill / 'SKILL.md').write_text('existing')
        self.install('--skill-only', fail=True)
        self.assertEqual((self.skill / 'SKILL.md').read_text(), 'existing')

    def test_preflight_and_port(self):
        self.install('--check')
        self.assertFalse(self.skill.exists())
        self.tool('ss', 'echo occupied')
        self.assertIn('47357', self.install('--local-only', fail=True))
        self.assertFalse((self.home / '.local/opt').exists())

    def test_partial_profile_preserved(self):
        profile = self.home / '.openclaw-agenthub'
        profile.mkdir()
        (profile / 'keep').touch()
        self.install('--local-only', fail=True)
        self.assertEqual(list(profile.iterdir()), [profile / 'keep'])

    def test_workspace_is_private_and_independent(self):
        project = self.base / 'agent-hub'
        (project / 'scripts').mkdir(parents=True)
        shutil.copytree(ROOT / 'templates/workspace', project / 'templates/workspace')
        script = project / 'scripts/init-workspace.sh'
        shutil.copyfile(ROOT / 'scripts/init-workspace.sh', script)
        subprocess.run(['bash', script], env=self.env, check=True, capture_output=True)
        workspace = self.base / 'agent-hub-workspace'
        self.assertEqual(workspace.stat().st_mode & 0o777, 0o700)
        self.assertTrue((workspace / '.git').is_dir())
        self.assertEqual(subprocess.check_output(['git', '-C', workspace, 'remote'], env=self.env), b'')
        self.assertNotEqual(subprocess.run(['bash', script], env=self.env, capture_output=True).returncode, 0)


if __name__ == '__main__':
    unittest.main()
