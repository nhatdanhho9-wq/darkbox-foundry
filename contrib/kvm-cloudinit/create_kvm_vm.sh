#!/usr/bin/env bash
# DarkBox Foundry — Optional Headless KVM + Cloud-Init VM Bootstrap
# Creates an isolated Ubuntu 24.04 or Debian 12 Zone 1 guest VM using
# cloud-localds + virt-install (or headless qemu-system-x86_64 fallback).
# Uses RFC 5737 documentation defaults ONLY (replace with your isolated bridge subnet).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

VM_NAME="foundry-z1"
DISTRO="ubuntu2404"
BASE_IMAGE=""
SSH_PUBKEY=""
FOUNDRY_USER="foundry"
REMOTE_WORKSPACE="/workspace"
REMOTE_ARSENAL="/opt/evo-arsenal"
VCPUS="4"
RAM_MB="8192"
DISK_GB="40"
VM_IFACE="en*"
IP_CIDR="198.51.100.20/24"
GATEWAY="198.51.100.1"
DNS_1="9.9.9.9"
DNS_2="1.1.1.1"
BRIDGE="virbr-foundry"
RUNTIME="auto"
WORK_DIR=""
INSTALL_CLIS=""
INSTALL_BROWSER=0
INSTALL_CHROME=0
INSTALL_TOOLCHAINS=""
ALLOW_GUEST_DOCKER=0
DRY_RUN=0
OFFLINE=0

usage() {
  cat <<'EOF'
Usage: create_kvm_vm.sh --base-image <path> --ssh-pubkey <path> [options]

Options:
  --name <name>               VM name / hostname (default: foundry-z1)
  --distro <ubuntu2404|debian12>
                              Guest cloud image profile (default: ubuntu2404)
  --base-image <path>         Path to local Ubuntu/Debian cloud qcow2/img base image
  --ssh-pubkey <path>         Path to SSH public key (.pub) injected via cloud-init
  --user <name>               Non-root guest user (default: foundry)
  --remote-workspace <path>   Absolute guest workspace dir (default: /workspace)
  --remote-arsenal <path>     Absolute guest Arsenal dir (default: /opt/evo-arsenal)
  --vcpus <n>                 vCPU count (default: 4)
  --ram-mb <mb>               RAM in MiB (default: 8192)
  --disk-gb <gb>              Overlay disk size in GiB (default: 40)
  --ip-cidr <cidr>            Guest static IPv4 CIDR (default RFC 5737: 198.51.100.20/24)
  --gateway <ip>              Guest gateway IPv4 (default RFC 5737: 198.51.100.1)
  --dns1 <ip>                 Primary DNS server (default: 9.9.9.9)
  --dns2 <ip>                 Secondary DNS server (default: 1.1.1.1)
  --iface <pattern>           Guest NIC match pattern (default: en*)
  --bridge <name>             Host bridge interface (default: virbr-foundry)
  --runtime <auto|libvirt|qemu>
                              Hypervisor launcher (default: auto)
  --work-dir <dir>            Directory for overlay disk & seed.iso (default: /var/lib/darkbox-kvm/<name>)
  --install-clis <list>       Optional Node 22 + vendor CLIs via cloud-init (codex, claude, opencode, all, none)
  --install-browser           Install Playwright + headless Chromium into /opt/pw-browsers during cloud-init
  --install-chrome            Install Playwright + official Google Chrome (dl.google.com) during cloud-init
  --install-toolchains <list> Optional guest toolchains (rust, go, ffmpeg, adb, db, all)
  --allow-guest-docker        Opt-in: add guest user to 'docker' group (off by default for least privilege)
  --offline                   Skip guest package downloads on isolated networks
  --dry-run                   Render templates and print commands without launching a VM
  -h, --help                  Show this help text
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --name) VM_NAME="$2"; shift 2 ;;
    --distro) DISTRO="$2"; shift 2 ;;
    --image|--base-image) BASE_IMAGE="$2"; shift 2 ;;
    --ssh-pubkey) SSH_PUBKEY="$2"; shift 2 ;;
    --user) FOUNDRY_USER="$2"; shift 2 ;;
    --workspace|--remote-workspace) REMOTE_WORKSPACE="$2"; shift 2 ;;
    --arsenal|--remote-arsenal) REMOTE_ARSENAL="$2"; shift 2 ;;
    --vcpus) VCPUS="$2"; shift 2 ;;
    --ram-mb) RAM_MB="$2"; shift 2 ;;
    --disk-gb) DISK_GB="$2"; shift 2 ;;
    --ip-cidr) IP_CIDR="$2"; shift 2 ;;
    --gateway) GATEWAY="$2"; shift 2 ;;
    --dns1) DNS_1="$2"; shift 2 ;;
    --dns2) DNS_2="$2"; shift 2 ;;
    --nic|--iface) VM_IFACE="$2"; shift 2 ;;
    --bridge) BRIDGE="$2"; shift 2 ;;
    --qemu) RUNTIME="qemu"; shift ;;
    --runtime) RUNTIME="$2"; shift 2 ;;
    --out-dir|--work-dir) WORK_DIR="$2"; shift 2 ;;
    --install-clis) INSTALL_CLIS="$2"; shift 2 ;;
    --install-browser) INSTALL_BROWSER=1; shift ;;
    --install-chrome) INSTALL_CHROME=1; shift ;;
    --install-toolchains) INSTALL_TOOLCHAINS="$2"; shift 2 ;;
    --allow-guest-docker) ALLOW_GUEST_DOCKER=1; shift ;;
    --offline) OFFLINE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ ! "$VM_NAME" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$ ]]; then
  echo "Invalid --name: $VM_NAME" >&2
  exit 2
fi
if [[ ! "$FOUNDRY_USER" =~ ^[A-Za-z_][A-Za-z0-9._-]{0,31}$ ]]; then
  echo "Invalid --user: $FOUNDRY_USER" >&2
  exit 2
fi
if [[ "$REMOTE_WORKSPACE" != /* || "$REMOTE_WORKSPACE" == "/" || "$REMOTE_WORKSPACE" == *".."* ]]; then
  echo "Invalid --remote-workspace (must be non-root absolute path without '..'): $REMOTE_WORKSPACE" >&2
  exit 2
fi
if [[ "$REMOTE_ARSENAL" != /* || "$REMOTE_ARSENAL" == "/" || "$REMOTE_ARSENAL" == *".."* ]]; then
  echo "Invalid --remote-arsenal (must be non-root absolute path without '..'): $REMOTE_ARSENAL" >&2
  exit 2
fi
if [[ "$DISTRO" != "ubuntu2404" && "$DISTRO" != "debian12" ]]; then
  echo "Unsupported --distro: $DISTRO (expected ubuntu2404 or debian12)" >&2
  exit 2
fi
if [[ "$RUNTIME" != "auto" && "$RUNTIME" != "libvirt" && "$RUNTIME" != "qemu" ]]; then
  echo "Unsupported --runtime: $RUNTIME (expected auto, libvirt, or qemu)" >&2
  exit 2
fi
if [[ "$OFFLINE" -eq 1 && ( -n "$INSTALL_CLIS" || "$INSTALL_BROWSER" -eq 1 || "$INSTALL_CHROME" -eq 1 || -n "$INSTALL_TOOLCHAINS" ) ]]; then
  echo "Cannot combine --offline with --install-clis, --install-browser, --install-chrome, or --install-toolchains." >&2
  exit 2
fi
if [[ "$DRY_RUN" -eq 0 && ( -z "$SSH_PUBKEY" || ! -f "$SSH_PUBKEY" ) ]]; then
  echo "Missing or unreadable --ssh-pubkey file: ${SSH_PUBKEY:-<unset>}" >&2
  exit 2
fi
if [[ "$DRY_RUN" -eq 0 && ( -z "$BASE_IMAGE" || ! -f "$BASE_IMAGE" ) ]]; then
  echo "Missing or unreadable --base-image file: ${BASE_IMAGE:-<unset>}" >&2
  if [[ "$DISTRO" == "ubuntu2404" ]]; then
    echo "Download Ubuntu 24.04 cloud image: https://cloud-images.ubuntu.com/noble/current/noble-server-cloudimg-amd64.img" >&2
  else
    echo "Download Debian 12 cloud image: https://cloud.debian.org/images/cloud/bookworm/latest/debian-12-generic-amd64.qcow2" >&2
  fi
  exit 2
fi

CLEANUP_DRY_DIR=""
if [[ -z "$WORK_DIR" ]]; then
  if [[ "$DRY_RUN" -eq 1 ]]; then
    WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/darkbox-kvm-dryrun-XXXXXX")"
    CLEANUP_DRY_DIR="$WORK_DIR"
    trap '[[ -n "$CLEANUP_DRY_DIR" ]] && rm -rf "$CLEANUP_DRY_DIR"' EXIT
  else
    WORK_DIR="/var/lib/darkbox-kvm/${VM_NAME}"
  fi
fi
mkdir -p "$WORK_DIR"

if [[ -n "$SSH_PUBKEY" && -f "$SSH_PUBKEY" ]]; then
  PUBKEY_CONTENT="$(tr -d '\r\n' < "$SSH_PUBKEY")"
elif [[ "$DRY_RUN" -eq 1 ]]; then
  PUBKEY_CONTENT="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDryRunPlaceholderKeyForTemplateValidation foundry@example.com"
else
  PUBKEY_CONTENT=""
fi
if [[ -z "$PUBKEY_CONTENT" ]]; then
  echo "SSH public key file is empty: $SSH_PUBKEY" >&2
  exit 2
fi

USER_DATA_OUT="${WORK_DIR}/user-data"
META_DATA_OUT="${WORK_DIR}/meta-data"
NET_CFG_OUT="${WORK_DIR}/network-config"
SEED_ISO="${WORK_DIR}/seed.iso"
OVERLAY_IMG="${WORK_DIR}/${VM_NAME}.qcow2"

render_template() {
  local src="$1"
  local dst="$2"
  python3 - "$src" "$dst" \
    "$VM_NAME" "$FOUNDRY_USER" "$PUBKEY_CONTENT" "$REMOTE_WORKSPACE" "$REMOTE_ARSENAL" \
    "$VM_IFACE" "$IP_CIDR" "$GATEWAY" "$DNS_1" "$DNS_2" "$OFFLINE" \
    "$INSTALL_CLIS" "$INSTALL_BROWSER" "$INSTALL_CHROME" "$INSTALL_TOOLCHAINS" "$ALLOW_GUEST_DOCKER" <<'PY'
import json, pathlib, sys
(
    src, dst, vm_name, user, pubkey, ws, ars,
    iface, ip_cidr, gw, dns1, dns2, offline,
    install_clis, install_browser, install_chrome, install_toolchains, allow_guest_docker,
) = sys.argv[1:]

extra_cmds = []
if offline != "1":
    cli_tokens = [t.strip().lower() for t in install_clis.replace(",", " ").split() if t.strip()]
    npm_pkgs = []
    for tok in cli_tokens:
        if tok == "none":
            continue
        elif tok == "codex":
            npm_pkgs.append("@openai/codex")
        elif tok == "claude":
            npm_pkgs.append("@anthropic-ai/claude-code")
        elif tok == "opencode":
            npm_pkgs.append("opencode-ai")
        elif tok == "all":
            npm_pkgs.extend(["@openai/codex", "@anthropic-ai/claude-code", "opencode-ai"])
        else:
            sys.stderr.write(f"Unsupported --install-clis entry: {tok} (expected: codex|claude|opencode|all|none)\n")
            raise SystemExit(2)
    npm_pkgs = list(dict.fromkeys(npm_pkgs))
    if npm_pkgs:
        extra_cmds.append("curl -fsSL https://deb.nodesource.com/setup_22.x -o /tmp/nodesource.sh && bash /tmp/nodesource.sh && rm -f /tmp/nodesource.sh && apt-get install -y --no-install-recommends nodejs")
        extra_cmds.append("npm install -g --no-audit --no-fund " + " ".join(npm_pkgs))

    tc_tokens = [t.strip().lower() for t in install_toolchains.replace(",", " ").split() if t.strip()]
    apt_pkgs = []
    want_rust = False
    for tok in tc_tokens:
        if tok == "none":
            continue
        elif tok == "rust":
            want_rust = True
        elif tok == "go":
            apt_pkgs.append("golang-go")
        elif tok == "ffmpeg":
            apt_pkgs.append("ffmpeg")
        elif tok == "adb":
            apt_pkgs.append("adb")
        elif tok == "db":
            apt_pkgs.extend(["sqlite3", "postgresql-client", "redis-tools"])
        elif tok == "all":
            want_rust = True
            apt_pkgs.extend(["golang-go", "ffmpeg", "adb", "sqlite3", "postgresql-client", "redis-tools"])
        else:
            sys.stderr.write(f"Unsupported --install-toolchains entry: {tok} (expected: rust|go|ffmpeg|adb|db|all|none)\n")
            raise SystemExit(2)
    apt_pkgs = list(dict.fromkeys(apt_pkgs))
    if apt_pkgs:
        extra_cmds.append("apt-get update && apt-get install -y --no-install-recommends " + " ".join(apt_pkgs))
    if want_rust:
        extra_cmds.append(
            "mkdir -p /opt/rust/rustup /opt/rust/cargo && "
            "RUSTUP_HOME=/opt/rust/rustup CARGO_HOME=/opt/rust/cargo "
            "curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | "
            "RUSTUP_HOME=/opt/rust/rustup CARGO_HOME=/opt/rust/cargo sh -s -- -y --profile minimal --no-modify-path && "
            "chmod -R a+rX /opt/rust && "
            "ln -sf /opt/rust/cargo/bin/rustc /usr/local/bin/rustc && "
            "ln -sf /opt/rust/cargo/bin/cargo /usr/local/bin/cargo"
        )
    if install_browser == "1":
        extra_cmds.append(
            "pip3 install --break-system-packages --no-cache-dir playwright && "
            "mkdir -p /opt/pw-browsers && "
            "playwright install-deps chromium && "
            "(PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT=180000 playwright install chromium "
            "|| PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT=180000 playwright install chromium) && "
            "chmod -R a+rX /opt/pw-browsers"
        )
    if install_chrome == "1":
        extra_cmds.append(
            "pip3 install --break-system-packages --no-cache-dir playwright && "
            "playwright install-deps chrome && "
            "playwright install chrome"
        )

extra_block = "".join(f'  - "{cmd}"\n' for cmd in extra_cmds)

text = pathlib.Path(src).read_text(encoding="utf-8")
repl = {
    "__PACKAGE_SETUP__": ("package_update: false" if offline == "1" else
                          pathlib.Path(src).with_name("packages.tmpl").read_text(encoding="utf-8").rstrip()),
    "__EXTRA_PROVISIONING__": extra_block,
    "__VM_HOSTNAME__": vm_name,
    "__FOUNDRY_USER__": user,
    "__FOUNDRY_GROUPS__": ("[docker]" if allow_guest_docker == "1" else "[]"),
    '"__SSH_AUTHORIZED_KEY__"': json.dumps(pubkey),
    "__SSH_AUTHORIZED_KEY__": pubkey,
    "__REMOTE_WORKSPACE__": ws,
    "__REMOTE_ARSENAL__": ars,
    "__VM_IFACE__": iface,
    "__VM_IP_CIDR__": ip_cidr,
    "__VM_GATEWAY__": gw,
    "__VM_DNS_1__": dns1,
    "__VM_DNS_2__": dns2,
}
for k, v in repl.items():
    text = text.replace(k, v)
pathlib.Path(dst).write_text(text, encoding="utf-8")
PY
}

render_template "${SCRIPT_DIR}/user-data.tmpl" "$USER_DATA_OUT"
render_template "${SCRIPT_DIR}/network-config.tmpl" "$NET_CFG_OUT"
cat > "$META_DATA_OUT" <<EOF
instance-id: ${VM_NAME}-01
local-hostname: ${VM_NAME}
EOF

OS_VARIANT="ubuntu24.04"
if [[ "$DISTRO" == "debian12" ]]; then
  OS_VARIANT="debian12"
fi

SELECTED_RUNTIME="$RUNTIME"
if [[ "$SELECTED_RUNTIME" == "auto" ]]; then
  if [[ "$DRY_RUN" -eq 1 ]] || command -v virt-install >/dev/null 2>&1; then
    SELECTED_RUNTIME="libvirt"
  else
    SELECTED_RUNTIME="qemu"
  fi
fi

BASE_IMG_DISPLAY="${BASE_IMAGE:-/path/to/${DISTRO}.qcow2}"
GUEST_IP="${IP_CIDR%%/*}"
KEY_PATH_HINT="${SSH_PUBKEY%.pub}"
KEY_PATH_HINT="${KEY_PATH_HINT:-~/.ssh/id_ed25519_foundry}"

print_foundry_snippet() {
  cat <<EOF

# Paste into foundry.toml to target this KVM Zone 1 VM:
[foundry]
backend = "ssh"
judge_backend = "docker"

[ssh]
host = "${GUEST_IP}"
user = "${FOUNDRY_USER}"
port = 22
key_path = "${KEY_PATH_HINT}"
remote_workspace = "${REMOTE_WORKSPACE}"
remote_arsenal = "${REMOTE_ARSENAL}"
strict_host_key_checking = "accept-new"
EOF
}

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[DRY-RUN] Rendered cloud-init files in ${WORK_DIR}:"
  echo "  - ${USER_DATA_OUT}"
  echo "  - ${META_DATA_OUT}"
  echo "  - ${NET_CFG_OUT}"
  echo "[DRY-RUN] cloud-localds -N ${NET_CFG_OUT} ${SEED_ISO} ${USER_DATA_OUT} ${META_DATA_OUT}"
  echo "[DRY-RUN] qemu-img create -f qcow2 -F qcow2 -b ${BASE_IMG_DISPLAY} ${OVERLAY_IMG} ${DISK_GB}G"
  if [[ "$SELECTED_RUNTIME" == "libvirt" ]]; then
    echo "[DRY-RUN] virt-install --name ${VM_NAME} --vcpus ${VCPUS} --memory ${RAM_MB} --os-variant ${OS_VARIANT} --import --graphics none --noautoconsole --disk path=${OVERLAY_IMG},format=qcow2,bus=virtio --disk path=${SEED_ISO},device=cdrom --network bridge=${BRIDGE},model=virtio"
  else
    echo "[DRY-RUN] qemu-system-x86_64 -name ${VM_NAME} -enable-kvm -cpu host -smp ${VCPUS} -m ${RAM_MB} -display none -serial file:${WORK_DIR}/serial.log -daemonize -pidfile ${WORK_DIR}/${VM_NAME}.pid -drive file=${OVERLAY_IMG},format=qcow2,if=virtio -drive file=${SEED_ISO},format=raw,media=cdrom,readonly=on -netdev bridge,id=net0,br=${BRIDGE} -device virtio-net-pci,netdev=net0"
  fi
  print_foundry_snippet
  exit 0
fi

for req in cloud-localds qemu-img; do
  if ! command -v "$req" >/dev/null 2>&1; then
    echo "Required binary not found in PATH: $req" >&2
    exit 1
  fi
done

cloud-localds -N "$NET_CFG_OUT" "$SEED_ISO" "$USER_DATA_OUT" "$META_DATA_OUT"
qemu-img create -f qcow2 -F qcow2 -b "$(realpath "$BASE_IMAGE")" "$OVERLAY_IMG" "${DISK_GB}G"

if [[ "$SELECTED_RUNTIME" == "libvirt" ]]; then
  command -v virt-install >/dev/null 2>&1 || { echo "virt-install not found" >&2; exit 1; }
  virt-install \
    --name "$VM_NAME" \
    --vcpus "$VCPUS" \
    --memory "$RAM_MB" \
    --os-variant "$OS_VARIANT" \
    --import \
    --graphics none \
    --noautoconsole \
    --disk "path=${OVERLAY_IMG},format=qcow2,bus=virtio" \
    --disk "path=${SEED_ISO},device=cdrom" \
    --network "bridge=${BRIDGE},model=virtio"
else
  command -v qemu-system-x86_64 >/dev/null 2>&1 || { echo "qemu-system-x86_64 not found" >&2; exit 1; }
  qemu-system-x86_64 \
    -name "$VM_NAME" \
    -enable-kvm \
    -cpu host \
    -smp "$VCPUS" \
    -m "$RAM_MB" \
    -display none -serial "file:${WORK_DIR}/serial.log" \
    -daemonize \
    -pidfile "${WORK_DIR}/${VM_NAME}.pid" \
    -drive "file=${OVERLAY_IMG},format=qcow2,if=virtio" \
    -drive "file=${SEED_ISO},format=raw,media=cdrom,readonly=on" \
    -netdev "bridge,id=net0,br=${BRIDGE}" \
    -device "virtio-net-pci,netdev=net0"
fi

echo "Provisioned DarkBox Foundry KVM Zone 1 VM '${VM_NAME}' (runtime=${SELECTED_RUNTIME}, ip=${IP_CIDR})."
print_foundry_snippet
