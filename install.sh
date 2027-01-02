#!/usr/bin/env bash
# DarkBox Foundry v0.4.7 — Zero-Prereq Blank-Machine Installer (Linux + macOS + Headless VPS)
# Checks/installs git, python3 >= 3.11, optional docker, optional node + vendor CLIs,
# clones or updates darkbox-foundry, and launches `foundry up`.
#
# Usage:
#   ./install.sh [--dry-run] [--check] [--dir DIR] [--repo URL] [--host HOST] [--port PORT]
#                [--with-docker] [--install-clis "codex claude"] [--no-docker-build] [--no-launch]
set -euo pipefail

REPO_URL="${FOUNDRY_REPO_URL:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || pwd)"
if [[ -f "${SCRIPT_DIR}/darkbox_foundry/cli.py" && -f "${SCRIPT_DIR}/pyproject.toml" ]]; then
  INSTALL_DIR="${FOUNDRY_DIR:-${SCRIPT_DIR}}"
else
  INSTALL_DIR="${FOUNDRY_DIR:-${HOME}/darkbox-foundry}"
fi

DRY_RUN=0
CHECK_ONLY=0
WITH_DOCKER=0
NO_DOCKER_BUILD=0
NO_LAUNCH=0
INSTALL_CLIS=""
HUD_HOST="127.0.0.1"
HUD_PORT="8787"

usage() {
  cat <<'EOF'
DarkBox Foundry v0.4.7 — Zero-Prereq Installer (Linux / macOS / Headless VPS)

Options:
  --dry-run                Print every planned step without modifying the machine
  --check                  Audit prerequisites, vendor CLIs, and headless hints, then exit
  --dir <path>             Target checkout directory (default: current checkout or ~/darkbox-foundry)
  --repo <url>             Git clone URL when installing on a blank machine
  --host <addr>            Web HUD bind host passed to `foundry up` (default: 127.0.0.1)
  --port <port>            Web HUD port passed to `foundry up` (default: 8787)
  --with-docker            Install Docker engine if missing (optional; recommended for Zone 1 isolation)
  --install-clis <list>    Optional space/comma-separated npm vendor CLIs (codex, claude, opencode)
  --no-docker-build        Pass --no-docker-build to `foundry up`
  --no-launch              Stop after install/setup without starting the Web HUD
  -h, --help               Show this help text
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --check) CHECK_ONLY=1; shift ;;
    --with-docker) WITH_DOCKER=1; shift ;;
    --no-docker-build) NO_DOCKER_BUILD=1; shift ;;
    --no-launch) NO_LAUNCH=1; shift ;;
    --dir) INSTALL_DIR="${2:?missing value for --dir}"; shift 2 ;;
    --repo) REPO_URL="${2:?missing value for --repo}"; shift 2 ;;
    --host) HUD_HOST="${2:?missing value for --host}"; shift 2 ;;
    --port) HUD_PORT="${2:?missing value for --port}"; shift 2 ;;
    --install-clis) INSTALL_CLIS="${2:?missing value for --install-clis}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

log() { printf '[foundry-install] %s\n' "$*"; }
warn() { printf '[foundry-install] WARN: %s\n' "$*" >&2; }

run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '[dry-run] %s\n' "$*"
  else
    log "+ $*"
    "$@"
  fi
}

SUDO=""
if [[ "${EUID:-$(id -u)}" -ne 0 ]] && command -v sudo >/dev/null 2>&1; then
  SUDO="sudo"
fi

OS_NAME="$(uname -s 2>/dev/null || echo Unknown)"
PKG_MGR="unknown"
if [[ "$OS_NAME" == "Darwin" ]]; then
  PKG_MGR="brew"
elif command -v apt-get >/dev/null 2>&1; then
  PKG_MGR="apt"
elif command -v dnf >/dev/null 2>&1; then
  PKG_MGR="dnf"
elif command -v pacman >/dev/null 2>&1; then
  PKG_MGR="pacman"
elif command -v zypper >/dev/null 2>&1; then
  PKG_MGR="zypper"
fi

IS_HEADLESS=0
if [[ "$OS_NAME" == "Linux" ]] && [[ -z "${DISPLAY:-}" ]] && [[ -z "${WAYLAND_DISPLAY:-}" ]]; then
  IS_HEADLESS=1
fi

find_python311() {
  local cand
  for cand in python3.13 python3.12 python3.11 python3; do
    if command -v "$cand" >/dev/null 2>&1; then
      if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
        command -v "$cand"
        return 0
      fi
    fi
  done
  return 1
}

print_headless_guidance() {
  cat <<EOF

=== Headless Linux Server Guidance ===
No local GUI display detected (\$DISPLAY is empty). Keep the Web HUD bound to 127.0.0.1:${HUD_PORT}.

1. On your laptop (separate terminal), forward loopback over SSH:
  ssh -L ${HUD_PORT}:127.0.0.1:${HUD_PORT} <user>@<your-server-host>
  Then open: http://127.0.0.1:${HUD_PORT}/

2. On this server (or via Web HUD -> Accounts & Roles -> Sign in on each row),
   sign in at least 2 isolated CLI slots (for example codex-main and codex-slot-2):
  - OpenAI Codex CLI:    codex login --device-auth
  - Claude Code CLI:     claude auth login
  - Antigravity CLI:     agy login --no-browser
  - Grok CLI:            grok login --device-auth
  - OpenCode CLI:        opencode auth login
  Example isolated slot: HOME="\$HOME/.darkbox-profiles/codex-main" codex login --device-auth
  Claude Code slot: CLAUDE_CONFIG_DIR="\$HOME/.darkbox-profiles/claude-main/.claude" HOME="\$HOME/.darkbox-profiles/claude-main" claude auth login
EOF
}

install_pkg() {
  local kind="$1"
  case "${PKG_MGR}:${kind}" in
    apt:git)     run_cmd ${SUDO} apt-get update -qq && run_cmd ${SUDO} apt-get install -y -qq git curl ca-certificates ;;
    apt:python)  run_cmd ${SUDO} apt-get update -qq && run_cmd ${SUDO} apt-get install -y -qq python3 python3-venv python3-pip ;;
    apt:docker)  run_cmd ${SUDO} apt-get update -qq && run_cmd ${SUDO} apt-get install -y -qq docker.io ;;
    apt:node)    run_cmd ${SUDO} apt-get update -qq && run_cmd ${SUDO} apt-get install -y -qq nodejs npm ;;
    dnf:git)     run_cmd ${SUDO} dnf install -y git curl ca-certificates ;;
    dnf:python)  run_cmd ${SUDO} dnf install -y python3 python3-pip ;;
    dnf:docker)  run_cmd ${SUDO} dnf install -y docker ;;
    dnf:node)    run_cmd ${SUDO} dnf install -y nodejs npm ;;
    pacman:git)    run_cmd ${SUDO} pacman -Sy --noconfirm git curl ca-certificates ;;
    pacman:python) run_cmd ${SUDO} pacman -Sy --noconfirm python python-pip ;;
    pacman:docker) run_cmd ${SUDO} pacman -Sy --noconfirm docker ;;
    pacman:node)   run_cmd ${SUDO} pacman -Sy --noconfirm nodejs npm ;;
    zypper:git)    run_cmd ${SUDO} zypper --non-interactive install git curl ca-certificates ;;
    zypper:python) run_cmd ${SUDO} zypper --non-interactive install python311 python311-pip ;;
    zypper:docker) run_cmd ${SUDO} zypper --non-interactive install docker ;;
    zypper:node)   run_cmd ${SUDO} zypper --non-interactive install nodejs npm ;;
    brew:git)    run_cmd brew install git ;;
    brew:python) run_cmd brew install python@3.12 ;;
    brew:docker) run_cmd brew install --cask docker ;;
    brew:node)   run_cmd brew install node ;;
    *)
      warn "No automatic package-manager rule for (${PKG_MGR}/${kind}). Install '${kind}' manually."
      return 1
      ;;
  esac
}

audit_environment() {
  local py_bin=""
  py_bin="$(find_python311 || true)"
  log "OS=${OS_NAME} pkg_mgr=${PKG_MGR} headless=${IS_HEADLESS} target_dir=${INSTALL_DIR}"
  if command -v git >/dev/null 2>&1; then
    log "git:     OK ($(git --version 2>/dev/null | head -n1))"
  else
    log "git:     MISSING"
  fi
  if [[ -n "$py_bin" ]]; then
    log "python3: OK (${py_bin} — $("$py_bin" --version 2>&1))"
  else
    log "python3: MISSING (requires >= 3.11)"
  fi
  if command -v docker >/dev/null 2>&1; then
    if docker info >/dev/null 2>&1; then
      log "docker:  OK (daemon reachable)"
    else
      log "docker:  INSTALLED (daemon not reachable; Zone 1 can fall back to local or start Docker)"
    fi
  else
    log "docker:  OPTIONAL (not installed; install Docker for isolated Zone 1 containers)"
  fi
  if command -v node >/dev/null 2>&1; then
    log "node:    OK ($(node --version 2>/dev/null))"
  else
    log "node:    OPTIONAL (needed only if installing npm vendor CLIs: codex/claude/opencode)"
  fi
  local cli found=()
  for cli in codex claude grok agy opencode; do
    if command -v "$cli" >/dev/null 2>&1; then
      found+=("$cli")
    fi
  done
  if [[ "${#found[@]}" -gt 0 ]]; then
    log "vendor CLIs found: ${found[*]}"
  else
    log "vendor CLIs found: none (demo mode still works with 0 credentials)"
  fi
  if [[ "$IS_HEADLESS" -eq 1 ]]; then
    print_headless_guidance
  fi
}

if [[ "$CHECK_ONLY" -eq 1 ]]; then
  audit_environment
  exit 0
fi

audit_environment

# macOS may ship a git shim before the command line tools are installed.
if [[ "$OS_NAME" == Darwin ]] && ! command -v brew >/dev/null 2>&1; then
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] Install Homebrew"
  else
    bootstrap="$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    /bin/bash -c "$bootstrap"
    export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
  fi
fi

# 1. Ensure git
if ! git --version >/dev/null 2>&1; then
  install_pkg git
fi

# 2. Ensure python3 >= 3.11
PY_BIN="$(find_python311 || true)"
if [[ -z "$PY_BIN" ]]; then
  install_pkg python
  if [[ "$DRY_RUN" -eq 1 ]]; then
    PY_BIN="python3"
  else
    PY_BIN="$(find_python311 || true)"
    if [[ -z "$PY_BIN" ]]; then
      echo "ERROR: Python >= 3.11 is required after installation. Please install Python 3.11+ and re-run." >&2
      exit 1
    fi
  fi
fi

# 3. Optional Docker
if [[ "$WITH_DOCKER" -eq 1 ]] && ! command -v docker >/dev/null 2>&1; then
  install_pkg docker || true
fi

# 4. Optional Node.js + Vendor CLIs
if [[ -n "$INSTALL_CLIS" ]]; then
  if ! command -v npm >/dev/null 2>&1; then
    install_pkg node || true
  fi
  norm_clis="$(printf '%s' "$INSTALL_CLIS" | tr ',' ' ')"
  for cli_name in $norm_clis; do
    case "$cli_name" in
      codex)    run_cmd npm install -g @openai/codex ;;
      claude)   run_cmd npm install -g @anthropic-ai/claude-code ;;
      opencode) run_cmd npm install -g opencode-ai ;;
      all)
        run_cmd npm install -g @openai/codex @anthropic-ai/claude-code opencode-ai
        ;;
      *)
        warn "Unknown vendor CLI '${cli_name}' (supported via npm: codex, claude, opencode)"
        ;;
    esac
  done
fi

# 5. Clone or update DarkBox Foundry repository
if [[ -f "${INSTALL_DIR}/darkbox_foundry/cli.py" ]]; then
  log "Using existing checkout at ${INSTALL_DIR}"
  if [[ -d "${INSTALL_DIR}/.git" ]] && [[ "${FOUNDRY_SKIP_PULL:-0}" != "1" ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      printf '[dry-run] git -C %q pull --ff-only (if clean & remote configured)\n' "${INSTALL_DIR}"
    elif git -C "${INSTALL_DIR}" remote get-url origin >/dev/null 2>&1 && [[ -z "$(git -C "${INSTALL_DIR}" status --porcelain 2>/dev/null)" ]]; then
      git -C "${INSTALL_DIR}" pull --ff-only || warn "git pull skipped (offline or diverged); continuing with local checkout"
    fi
  fi
else
  if [[ -z "$REPO_URL" && "$DRY_RUN" -eq 0 ]]; then
    echo "Pass --repo URL or run this script in your checkout." >&2
    exit 2
  fi
  run_cmd git clone --depth 1 -- "${REPO_URL}" "${INSTALL_DIR}"
fi

# 6. Install editable package into user/venv Python when pip is available (zero runtime deps)
if [[ "$DRY_RUN" -eq 1 ]]; then
  printf '[dry-run] %q -m pip install --no-deps -e %q (optional)\n' "${PY_BIN}" "${INSTALL_DIR}"
else
  if "${PY_BIN}" -m pip --version >/dev/null 2>&1; then
    "${PY_BIN}" -m pip install --no-deps -e "${INSTALL_DIR}" >/dev/null 2>&1 || \
      "${PY_BIN}" -m pip install --user --no-deps -e "${INSTALL_DIR}" >/dev/null 2>&1 || \
      warn "Optional editable pip install skipped (running directly via ${PY_BIN} -m darkbox_foundry.cli)"
  fi
fi

# 7. Launch 1-command onboarding (`foundry up`)
UP_ARGS=(up --host "${HUD_HOST}" --port "${HUD_PORT}")
if [[ "$NO_DOCKER_BUILD" -eq 1 ]]; then
  UP_ARGS+=(--no-docker-build)
fi
if [[ "$NO_LAUNCH" -eq 1 ]]; then
  UP_ARGS+=(--no-serve)
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  printf '[dry-run] cd %q && %q -m darkbox_foundry.cli %s\n' "${INSTALL_DIR}" "${PY_BIN}" "${UP_ARGS[*]}"
  exit 0
fi

cd "${INSTALL_DIR}"
if command -v foundry >/dev/null 2>&1; then
  exec foundry "${UP_ARGS[@]}"
else
  exec "${PY_BIN}" -m darkbox_foundry.cli "${UP_ARGS[@]}"
fi
