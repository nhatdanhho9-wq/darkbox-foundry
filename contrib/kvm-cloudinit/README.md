# Optional KVM + Cloud-Init Sandbox Bootstrap (`contrib/kvm-cloudinit/`)

> **Optional for Linux Server SysAdmins:** Docker (`backend = "docker"`) remains the recommended default for 90% of desktop, macOS, WSL2, and single-workstation users. Use this optional kit only if you operate a Linux server with hardware virtualization (`/dev/kvm`) and want a dedicated Linux guest kernel + host-side Layer-3 firewall for unattended 4–6 agent runs via `backend = "ssh"`.

---

## Included Files

| File | Purpose |
|---|---|
| [`create_kvm_vm.sh`](create_kvm_vm.sh) | Headless Ubuntu 24.04 / Debian 12 cloud-image bootstrap using `cloud-localds` + `virt-install` (or direct `qemu-system-x86_64` fallback). Supports `--dry-run`. |
| [`user-data.tmpl`](user-data.tmpl) | Cloud-init `#cloud-config` provisioning a non-root `foundry` user, SSH key auth only (password & root SSH disabled), Python 3 / Git / Docker, `/workspace`, and `/opt/evo-arsenal`. |
| [`packages.tmpl`](packages.tmpl) | Default guest package list. Use `--offline` to skip downloads on isolated bridges and supply a base image with the required tools. |
| [`network-config.tmpl`](network-config.tmpl) | Cloud-init v2 static network template using **RFC 5737 documentation placeholders** (`198.51.100.20/24`) — replace with your isolated bridge subnet. |
| [`firewall_l3.sh`](firewall_l3.sh) | Host-side L3 `nftables` / `iptables` template blocking VM egress to internal LAN subnets and cloud metadata (`169.254.169.254/32`) while preserving operator SSH access. Supports `--dry-run` and `--teardown`. |

---

## Prerequisites (Linux KVM Host)

- Linux host with `/dev/kvm` enabled (`egrep -c '(vmx|svm)' /proc/cpuinfo` > 0)
- `qemu-system-x86_64`, `qemu-img`, `cloud-localds` (`cloud-image-utils` package)
- Optional: `virt-install` (`virtinst` + `libvirt-daemon-system`) for libvirt-managed guests
- `nft` (`nftables`) or `iptables` for host-side Layer-3 firewall rules

```bash
# Ubuntu / Debian host packages
sudo apt-get update && sudo apt-get install -y \
  qemu-kvm qemu-utils cloud-image-utils virtinst libvirt-daemon-system nftables
```

---

## 1. Provision an Isolated KVM Sandbox VM

Direct QEMU requires an existing bridge permitted by the host's QEMU bridge helper.
The launcher writes the guest console to `serial.log` in the work directory.
Use `--iface ens3` for a Debian 12 genericcloud guest with that device name.
For an offline boot, include cloud-init, OpenSSH, Python and tar in the base image.
The `--offline` switch skips package downloads. Configure the firewall separately.

All examples below use RFC 5737 documentation addresses (`198.51.100.0/24`). Substitute your dedicated VM bridge subnet and SSH public key.

```bash
# Generate a dedicated SSH keypair for DarkBox Foundry Zone 1 access
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_foundry -N "" -C "darkbox-foundry-z1"

# Dry-run first to inspect rendered cloud-init templates and launch command
./contrib/kvm-cloudinit/create_kvm_vm.sh \
  --name foundry-z1 \
  --distro ubuntu2404 \
  --base-image /var/lib/libvirt/images/noble-server-cloudimg-amd64.img \
  --ssh-pubkey ~/.ssh/id_ed25519_foundry.pub \
  --ip-cidr 198.51.100.20/24 \
  --gateway 198.51.100.1 \
  --bridge virbr-foundry \
  --vcpus 8 \
  --ram-mb 16384 \
  --disk-gb 80 \
  --dry-run

# Launch headless VM with Node 22 + CLIs, Playwright Chromium, and full toolchains (remove --dry-run)
sudo ./contrib/kvm-cloudinit/create_kvm_vm.sh \
  --name foundry-z1 \
  --distro ubuntu2404 \
  --base-image /var/lib/libvirt/images/noble-server-cloudimg-amd64.img \
  --ssh-pubkey ~/.ssh/id_ed25519_foundry.pub \
  --ip-cidr 198.51.100.20/24 \
  --gateway 198.51.100.1 \
  --bridge virbr-foundry \
  --install-clis "codex claude" \
  --install-browser \
  --install-toolchains "rust go ffmpeg adb db"
```

`create_kvm_vm.sh` automatically prints the matching `[foundry]` + `[ssh]` block ready to paste into `foundry.toml` (pass `--install-chrome` instead of `--install-browser` if your network reaches `dl.google.com` faster than Playwright's CDN). For standalone vendor CLIs such as `agy` or `grok`, copy their binaries into `/opt/evo-arsenal/bin` on the guest (already on `$PATH` via `/etc/profile.d/darkbox-foundry.sh`).

---

## 2. Apply Host-Side L3 Firewall Rules

Block the sandbox VM bridge from reaching your internal LAN, RFC 1918 / RFC 6598 subnets, or cloud metadata endpoints while allowing management SSH:

```bash
# Preview generated nftables/iptables rules without applying
./contrib/kvm-cloudinit/firewall_l3.sh \
  --backend nft \
  --vm-iface virbr-foundry \
  --vm-subnet 198.51.100.0/24 \
  --allow-mgmt-ip 198.51.100.1 \
  --block-rfc1918 \
  --dry-run

# Apply on the KVM host (requires root)
sudo ./contrib/kvm-cloudinit/firewall_l3.sh \
  --backend nft \
  --vm-iface virbr-foundry \
  --vm-subnet 198.51.100.0/24 \
  --allow-mgmt-ip 198.51.100.1 \
  --block-rfc1918

# Remove rules cleanly later
sudo ./contrib/kvm-cloudinit/firewall_l3.sh --backend nft --teardown
```

---

## 3. Connect DarkBox Foundry with `backend = "ssh"`

Configure `[foundry]` and `[ssh]` in `foundry.toml` (works identically for KVM, Proxmox, Hyper-V Linux VMs, or cloud VPS hosts):

```toml
[foundry]
name = "kvm-sandbox-run"
backend = "ssh"
judge_backend = "docker"  # Keep Zone 2 verification & Judges isolated from the host too

[ssh]
host = "198.51.100.20"
user = "foundry"
port = 22
key_path = "~/.ssh/id_ed25519_foundry"
remote_workspace = "/workspace"
remote_arsenal = "/opt/evo-arsenal"
strict_host_key_checking = "accept-new"
```

Verify SSH reachability and run:

```bash
ssh -i ~/.ssh/id_ed25519_foundry -o StrictHostKeyChecking=accept-new foundry@198.51.100.20 'id && ls -ld /workspace /opt/evo-arsenal'
python3 -m darkbox_foundry.cli -c foundry.toml run --serve 8787
```

---

## Verification Scope

- **Automated CI / Container Tests (`tests/test_ssh_backend.py`):** Verify `bash -n` syntax on `create_kvm_vm.sh` and `firewall_l3.sh`, `--dry-run` template rendering for both `libvirt` (`virt-install` + `cloud-localds`) and direct `qemu` (`qemu-system-x86_64`), `--dry-run` rule generation for both `nft` and `iptables`, and zero private-IP/secret hygiene across all kit files.
- **Not Executed Inside CI Containers:** Live nested KVM VM booting (`virt-install` / `qemu-system-x86_64` guest boot) and host kernel `nft`/`iptables` rule application are not executed inside container/CI runs; always validate on your target KVM host with `--dry-run` before launching a production guest.
- **Real OpenSSH Transport Proof:** End-to-end key-authenticated OpenSSH command execution and `tar` workspace round-trip (`upload_round` / `download_round`) are verified against a real loopback `sshd` instance in `tests/test_ssh_backend.py`.

### Separate host test on Linux KVM

A Debian 12 genericcloud guest booted with `--qemu --offline --iface ens3`,
two vCPUs, 1024 MiB RAM and a 4 GiB overlay. Cloud-init reported `status: done`.
A dedicated bridge and network namespace kept the test separate from the host LAN.
The guest reached a controlled HTTP server on a routed test subnet. Applying
`firewall_l3.sh --backend nft --block-all-egress` on that bridge timed out
the same IPv4 request. Management SSH still worked. Teardown restored HTTP.
This test covers direct QEMU and nftables. Libvirt and iptables remain dry-run checks.
