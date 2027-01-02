"""Expose the same stdlib scanner to the standalone Hard Skill and Foundry.

The wheel ships skills under darkbox_foundry/, the source checkout beside it.
Resolve only the bundled script relative to this module, never an operator's
configured skills_dir, Arsenal, working directory or PATH.
"""
from pathlib import Path
from runpy import run_path

_package = Path(__file__).resolve().parent
_root = _package if (_package / "skills").is_dir() else _package.parent
_gate = run_path(str(_root / "skills/darkbox-security-hygiene/scripts/secret_git_gate.py"))

SECRET_PATTERNS = _gate["SECRET_PATTERNS"]
PRIVATE_IP_PATTERNS = _gate["PRIVATE_IP_PATTERNS"]
SKIP_DIRS = _gate["SKIP_DIRS"]
iter_files = _gate["iter_files"]
redact_secret_patterns = _gate["redact_secret_patterns"]
scan_secret_stream = _gate["scan_secret_stream"]
scan_git_objects = _gate["scan_git_objects"]
forbidden_name = _gate["forbidden_name"]
scan_payload = _gate["scan_payload"]
