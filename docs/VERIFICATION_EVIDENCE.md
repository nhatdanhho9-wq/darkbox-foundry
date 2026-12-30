# DarkBox Foundry 0.4.0 verification

## Linux release checks

**116/116 tests OK (~35s, 0 skipped).** The full run used Python 3.12 and the local Docker Engine with the sandbox image already built. There were no skipped tests. The browser client uses Playwright separately from the standard-library runtime.

```bash
python3 -m py_compile darkbox_foundry/*.py tests/*.py scripts/*.py
python3 -m unittest discover -s tests -v
```

## Isolation and execution

- Docker verification reported `uid=10001 CapEff=0 net=lo`. The workspace rejected a write with `Read-only file system`. Two Judge containers returned distinct hostnames and rejected writes to the workspace, Arsenal and separate profiles.
- The SSH tests covered input validation, quoting, stdin, timeout handling and local shell execution. The transfer test ran two peers in a separate directory and returned ordinary files and inbox entries using tar. An ephemeral loopback OpenSSH server also authenticated a temporary key, executed a command, and transferred a workspace with tar in both directions. No external VPS was contacted. KVM provisioning and firewall tests used dry runs.
- Repository hygiene with private-IP checking returned `{"clean": true, "hits": []}`.

## Browser acceptance

Chromium reached the HUD through the VM LAN interface from a separate Docker network namespace. Both viewports returned HTTP 200 for the document and live data. Both rendered the Ready dot as `rgb(34, 197, 94)`. Pause, Resume, project creation, Send & Run, asking the Co-Pilot, sending its plan to the board and switching back succeeded. The preview opened in another tab and showed 75% availability. The browser scrolled to the history control before measuring its distance from the last visible message.

| Viewport | Horizontal overflow | Expanded overlap | Board clearance | Browser errors |
|---|---:|---:|---:|---:|
| 1440 × 900 | 0 px | 0 px | 22 px | 0 |
| 390 × 844 | 0 px | 0 px | 26 px | 0 |

On a fresh local HUD, Chromium typed `Check both peers` with `page.keyboard.type` and clicked Send & Run. The POST to `/api/inject` returned HTTP 200. Alpha retried on slot 2. Alpha and Beta each wrote a file and a board entry. Verification exited 0. The same page displayed `Verified both peer files` and 97.2 from a deterministic reviewer. This fixture does not establish vendor Council approval.

The earlier authenticated AGY run recorded 53.78 + 60.09 + 29.86 = 143.73 seconds of cumulative agent time. With parallel builders, estimated wall-clock time was about 90 seconds plus overhead.

## Reproduce the browser check

On the trusted test host, start an idle disposable demo with
`python3 -m darkbox_foundry.cli demo --host 0.0.0.0 --port 8080`.
From a separate Playwright client, set `DEMO_URL` to the published URL and run
`python3 scripts/check_demo.py "$DEMO_URL" "$HOME/foundry-browser-proof"`.
Use a fresh demo to avoid changing an active project. Keep the output private.
The browser writes traces, JSON reports and PNGs for both viewports.

The wheel build included the Pulse HTML and PNG and the sandbox Dockerfile.
The Linux tests exercise the Windows installer contract as text. They do not
establish a clean Windows or macOS installation or vendor authentication.
