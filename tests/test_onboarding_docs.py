"""Exercise the published first-run instructions without installing anything."""
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
REPO = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["urls"]["Repository"]
RAW = REPO.replace("github.com/", "raw.githubusercontent.com/") + "/HEAD"
GUIDES = {
    name: (ROOT / name).read_text(encoding="utf-8").split("```text", 1)[0]
    for name in ("README.md", "README.vi.md")
}


class FirstRunDocsTests(unittest.TestCase):
    def test_direct_installer_sources_and_separate_tunnel(self):
        for name, guide in GUIDES.items():
            with self.subTest(guide=name):
                self.assertNotRegex(guide, r"<(?:repo-raw-url|url-raw-repo)>|Read-Host|read -r repo")
                for script in ("install.sh", "install.ps1"):
                    self.assertIn(f"{RAW}/{script}", guide)
                self.assertIn(f'-RepoUrl "{REPO}.git"', guide)
                self.assertIn("-NoLaunch", guide)
                self.assertIn(r".\start.bat --live", guide)
                self.assertIn("ssh -N -L 8787:127.0.0.1:8787", guide)
                for commands in re.findall(r"```(?:bash|powershell)\n(.*?)```", guide, re.S):
                    if "ssh -N -L" in commands:
                        self.assertNotRegex(commands, r"login|install\.|start\.")

    @unittest.skipIf(os.name == "nt", "Bash installer requires POSIX")
    @unittest.skipUnless(shutil.which("bash"), "Bash installer requires Bash")
    def test_published_bash_install_dry_run_outside_checkout(self):
        for name, guide in GUIDES.items():
            with self.subTest(guide=name), tempfile.TemporaryDirectory() as tmp:
                shutil.copyfile(ROOT / "install.sh", Path(tmp) / "install.sh")
                line = next(line for line in guide.splitlines() if line.startswith("bash install.sh --repo "))
                args = shlex.split(line)
                self.assertEqual(args[3], REPO + ".git")
                result = subprocess.run(
                    [*args[:2], "--dry-run", *args[2:]], cwd=tmp, text=True,
                    env={"HOME": tmp, "PATH": os.environ["PATH"]},
                    capture_output=True, timeout=25, check=True,
                )
                self.assertIn("npm install -g @openai/codex", result.stdout)
                self.assertIn(f"git clone --depth 1 -- {REPO}.git", result.stdout)
                self.assertIn("up --host 127.0.0.1 --port 8787 --no-serve", result.stdout)
                self.assertFalse((Path(tmp) / "darkbox-foundry").exists())

    def test_launch_modes_two_builders_and_opt_in_docker(self):
        for name, guide in GUIDES.items():
            with self.subTest(guide=name):
                for mode, port in (("python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080", 8080),
                                   ("./start.sh --live", 8787)):
                    self.assertTrue(any(mode in line and f"http://127.0.0.1:{port}/" in line
                                        for line in guide.splitlines()), f"{mode} needs its own URL")
                for marker in ("codex-main", "codex-slot-2", "codex-judge", "foundry.toml",
                               "python3 -m darkbox_foundry.cli doctor --seed-profiles",
                               'docker_network = "none"', 'docker_network = "bridge"',
                               "allow_oauth_egress = false", "allow_oauth_egress = true",
                               "run --docker-network bridge --allow-oauth-egress"):
                    self.assertIn(marker, guide)
                self.assertIn("Builder · Primary" if name == "README.md" else "Xây dựng · Chính", guide)

    def test_both_guides_link_the_full_walkthrough(self):
        from scripts.capture_council_gaps import REQUIRED_SHOTS

        for name in GUIDES:
            guide = (ROOT / name).read_text(encoding="utf-8")
            links = re.findall(r"\]\(docs/assets/council-gaps/([^)]+\.png)\)", guide)
            with self.subTest(guide=name):
                self.assertCountEqual(links, REQUIRED_SHOTS)
                self.assertLessEqual(len(guide.splitlines()), 350)
