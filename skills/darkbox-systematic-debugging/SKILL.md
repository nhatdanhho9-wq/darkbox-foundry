---
name: darkbox-systematic-debugging
description: Diagnose bugs and test failures from verified root cause first, never via blind trial-and-error patching, and lock every fix with a regression test.
---

# DarkBox Systematic Debugging Skill

Whenever a test fails, a build breaks, or a Zone 2 Judge flags a blocker:

1. **Reproduce deterministically first:** Capture the exact failing command, exit code, stack trace, or HTTP/DOM response before editing a single line.
2. **Trace the true root cause:** Inspect the full call chain, inputs, OS differences (Windows `USERPROFILE`/CRLF/Winsock vs POSIX), minimal daemon/systemd environments (check `/proc/<pid>/environ` when `gh`/`git`/CLIs work interactively yet fail in a service due to missing `HOME` or leaked `XAI_API_KEY`/`GROK_AUTH*`), non-default backends (`backend="ssh"` KVM must not accidentally invoke host `docker run` for Layer 1 verification, newly added/cloned HUD profiles must auto-sync to the remote SSH/KVM host or workers fail immediately in `<1s` with missing OAuth, and SSH workers need `ServerAliveCountMax=6` + generous `round_timeout_sec >= 1800s` so heavy parallel builds never get cut off right at the finish line), Docker non-root UID `10001` permission failures on `0700`/`0600` workspace trees (use a read-only copy with `0755` for executables and `0644` for data while keeping the outer temp root `0700`), Layer 1 `verify_timeout_sec` exhaustion on growing test suites (default `300s`, configurable `60–1800s` — never confuse a `120s` timeout kill with a code failure), symlinked or custom profile paths outside `$HOME/.darkbox-profiles`, container mounts, and live logs. Surface secret-redacted upstream CLI stderr/exit-code details instead of opaque `"exited with code 1"` errors, and never mask failures with broad `try/except: pass`, hardcoded sleep hacks, or relaxed test assertions.
3. **Verify one hypothesis at a time:** Confirm why the bug occurs, then apply the smallest surgical fix at the root layer rather than patching downstream symptoms.
4. **Lock every fix with a regression test:** Write or extend a test that fails before your fix and passes after it (covering edge cases, invalid input, or adversarial user clicks).
5. **Re-run the full relevant suite:** Confirm zero collateral regressions and quote real observed output in your round report.
