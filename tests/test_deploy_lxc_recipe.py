"""Integrity and safety tests for the Proxmox single-LXC provisioning recipe."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LXC_DIR = ROOT / "deploy" / "proxmox-lxc"

SCRIPTS = [
    LXC_DIR / "create-templatecraftz-lxc.sh",
    LXC_DIR / "install-inside-lxc.sh",
    LXC_DIR / "update-templatecraftz-lxc.sh",
]


def test_lxc_recipe_scripts_exist_executable_and_valid_bash():
    for script in SCRIPTS:
        assert script.exists(), f"Missing LXC recipe script: {script}"
        assert os.access(script, os.X_OK), f"Script must be executable (+x): {script}"
        text = script.read_text(encoding="utf-8")
        assert text.startswith("#!/usr/bin/env bash"), f"Missing bash shebang in {script.name}"
        assert "set -euo pipefail" in text, f"Missing strict mode in {script.name}"

        res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"Bash syntax error in {script.name}: {res.stderr}"


def test_lxc_recipe_has_no_hardcoded_lab_secrets_or_private_ips():
    forbidden = re.compile(r"4t0m0s|2e42fbc7|x2fDKB6Q|ghp_|FYsoyt2m")
    for script in SCRIPTS:
        text = script.read_text(encoding="utf-8")
        assert not forbidden.search(text), f"Hardcoded secret found in {script.name}"


def test_lxc_installer_supports_all_in_one_postgresql_sqlite_and_external():
    installer = (LXC_DIR / "install-inside-lxc.sh").read_text(encoding="utf-8")
    for mode in ("postgresql", "sqlite", "external"):
        assert mode in installer
    assert "chmod 600" in installer
    assert "gunicorn config.wsgi:application" in installer
    assert "http://127.0.0.1/api/v1/health" in installer
