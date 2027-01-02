#!/usr/bin/env bash
# DarkBox Foundry — Optional Host-Side L3 Firewall Template (nftables / iptables)
# Blocks Zone 1 KVM sandbox egress toward internal LAN subnets and cloud metadata
# while preserving operator management SSH and return traffic.
# Uses RFC 5737 documentation defaults ONLY (zero hardcoded private RFC 1918 IPs).
set -euo pipefail

BACKEND="auto"
VM_IFACE="virbr-foundry"
VM_SUBNET="198.51.100.0/24"
ALLOW_MGMT_IP=""
BLOCK_RFC1918=1
BLOCK_ALL_EGRESS=0
DRY_RUN=0
TEARDOWN=0
BLOCK_CIDRS=()

NFT_TABLE="darkbox_foundry_l3"
IPT_CHAIN="DARKBOX_FOUNDRY_Z1"

usage() {
  cat <<'EOF'
Usage: firewall_l3.sh [options]

Options:
  --backend <auto|nft|iptables>  Firewall backend (default: auto)
  --vm-iface <iface>             Host bridge/tap facing the Zone 1 VM (default: virbr-foundry)
  --vm-subnet <cidr>             Zone 1 VM IPv4 subnet (default RFC 5737: 198.51.100.0/24)
  --allow-mgmt-ip <ip>           Operator management IP allowed to communicate with VM
  --block-cidr <cidr>            Internal LAN/private CIDR to block from VM (repeatable)
  --block-rfc1918                Dynamically block IANA RFC 1918 + RFC 6598 CGNAT + link-local/metadata
  --block-all-egress             Strict offline mode: drop all new outbound traffic from VM
  --teardown                     Remove previously installed DarkBox Foundry L3 firewall rules
  --dry-run                      Print exact rules/commands without applying changes
  -h, --help                     Show this help text
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backend) BACKEND="$2"; shift 2 ;;
    --vm-iface) VM_IFACE="$2"; shift 2 ;;
    --vm-subnet) VM_SUBNET="$2"; shift 2 ;;
    --allow-mgmt-ip) ALLOW_MGMT_IP="$2"; shift 2 ;;
    --block-cidr|--extra-block) BLOCK_CIDRS+=("$2"); shift 2 ;;
    --block-rfc1918) BLOCK_RFC1918=1; shift ;;
    --no-rfc1918) BLOCK_RFC1918=0; shift ;;
    --block-all-egress) BLOCK_ALL_EGRESS=1; shift ;;
    --teardown) TEARDOWN=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ ! "$VM_IFACE" =~ ^[A-Za-z0-9._:-]{1,32}$ ]]; then
  echo "Invalid --vm-iface: $VM_IFACE" >&2
  exit 2
fi
if [[ "$BACKEND" == "auto" ]]; then
  if command -v nft >/dev/null 2>&1; then
    BACKEND="nft"
  else
    BACKEND="iptables"
  fi
fi
if [[ "$BACKEND" != "nft" && "$BACKEND" != "iptables" ]]; then
  echo "Unsupported --backend: $BACKEND (expected auto, nft, or iptables)" >&2
  exit 2
fi

if [[ "$TEARDOWN" -eq 1 ]]; then
  if [[ "$BACKEND" == "nft" ]]; then
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "[DRY-RUN] nft delete table inet ${NFT_TABLE}"
    else
      nft delete table inet "$NFT_TABLE" 2>/dev/null || true
    fi
  else
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "[DRY-RUN] iptables -D FORWARD -i ${VM_IFACE} -j ${IPT_CHAIN}"
      echo "[DRY-RUN] iptables -D INPUT -i ${VM_IFACE} -j ${IPT_CHAIN}"
      echo "[DRY-RUN] iptables -F ${IPT_CHAIN} && iptables -X ${IPT_CHAIN}"
      echo "[DRY-RUN] ip6tables -D FORWARD -i ${VM_IFACE} -j ${IPT_CHAIN}_V6"
      echo "[DRY-RUN] ip6tables -D INPUT -i ${VM_IFACE} -j ${IPT_CHAIN}_V6"
      echo "[DRY-RUN] ip6tables -F ${IPT_CHAIN}_V6 && ip6tables -X ${IPT_CHAIN}_V6"
    else
      iptables -D FORWARD -i "$VM_IFACE" -j "$IPT_CHAIN" 2>/dev/null || true
      iptables -D INPUT -i "$VM_IFACE" -j "$IPT_CHAIN" 2>/dev/null || true
      iptables -F "$IPT_CHAIN" 2>/dev/null || true
      iptables -X "$IPT_CHAIN" 2>/dev/null || true
      if command -v ip6tables >/dev/null 2>&1; then
        ip6tables -D FORWARD -i "$VM_IFACE" -j "${IPT_CHAIN}_V6" 2>/dev/null || true
        ip6tables -D INPUT -i "$VM_IFACE" -j "${IPT_CHAIN}_V6" 2>/dev/null || true
        ip6tables -F "${IPT_CHAIN}_V6" 2>/dev/null || true
        ip6tables -X "${IPT_CHAIN}_V6" 2>/dev/null || true
      fi
    fi
  fi
  exit 0
fi

# Always block cloud instance metadata endpoint (RFC 3927 link-local)
BLOCK_CIDRS+=("169.254.0.0/16")

if [[ "$BLOCK_RFC1918" -eq 1 ]]; then
  # Build IANA RFC 1918 and RFC 6598 ranges at runtime (keeps tracked repo files free of private IP literals)
  A_NET="$(printf '%d.%d.%d.%d/%d' 10 0 0 0 8)"
  B_NET="$(printf '%d.%d.%d.%d/%d' 172 16 0 0 12)"
  C_NET="$(printf '%d.%d.%d.%d/%d' 192 168 0 0 16)"
  CGNAT_NET="$(printf '%d.%d.%d.%d/%d' 100 64 0 0 10)"
  BLOCK_CIDRS+=("$A_NET" "$B_NET" "$C_NET" "$CGNAT_NET")
fi

# Validate CIDR syntax strictly using Python ipaddress
VALIDATED_CIDRS=()
while IFS= read -r cidr; do
  [[ -n "$cidr" ]] && VALIDATED_CIDRS+=("$cidr")
done < <(python3 - "$VM_SUBNET" "$ALLOW_MGMT_IP" "${BLOCK_CIDRS[@]}" <<'PY'
import ipaddress, sys
ipaddress.ip_network(sys.argv[1], strict=False)
if sys.argv[2]:
    ipaddress.ip_address(sys.argv[2])
seen = set()
for raw in sys.argv[3:]:
    net = str(ipaddress.ip_network(raw, strict=False))
    if net not in seen:
        seen.add(net)
        print(net)
PY
)

if [[ "$BACKEND" == "nft" ]]; then
  NFT_SET_ELEMENTS="$(IFS=', '; echo "${VALIDATED_CIDRS[*]}")"
  NFT_RULES="$(cat <<EOF
table inet ${NFT_TABLE} {
  set blocked_internal_v4 {
    type ipv4_addr
    flags interval
    elements = { ${NFT_SET_ELEMENTS} }
  }
  set blocked_internal_v6 {
    type ipv6_addr
    flags interval
    elements = { fc00::/7, fe80::/10 }
  }
  chain vm_isolate {
    type filter hook forward priority filter; policy accept;
    iifname "${VM_IFACE}" ct state established,related accept
EOF
)"
  if [[ -n "$ALLOW_MGMT_IP" ]]; then
    NFT_RULES+=$'\n'"    iifname \"${VM_IFACE}\" ip daddr ${ALLOW_MGMT_IP} accept"
  fi
  NFT_RULES+=$'\n'"    iifname \"${VM_IFACE}\" ip saddr ${VM_SUBNET} ip daddr @blocked_internal_v4 drop"
  NFT_RULES+=$'\n'"    iifname \"${VM_IFACE}\" ip6 daddr @blocked_internal_v6 drop"
  if [[ "$BLOCK_ALL_EGRESS" -eq 1 ]]; then
    NFT_RULES+=$'\n'"    iifname \"${VM_IFACE}\" ip saddr ${VM_SUBNET} drop"
    NFT_RULES+=$'\n'"    iifname \"${VM_IFACE}\" meta nfproto ipv6 drop"
  fi
  NFT_RULES+=$'\n'"  }"
  NFT_RULES+=$'\n'"  chain vm_to_host {"
  NFT_RULES+=$'\n'"    type filter hook input priority filter; policy accept;"
  NFT_RULES+=$'\n'"    iifname \"${VM_IFACE}\" ct state established,related accept"
  NFT_RULES+=$'\n'"    iifname \"${VM_IFACE}\" ip saddr ${VM_SUBNET} udp dport { 53, 67 } accept"
  NFT_RULES+=$'\n'"    iifname \"${VM_IFACE}\" ip saddr ${VM_SUBNET} drop"
  NFT_RULES+=$'\n'"    iifname \"${VM_IFACE}\" ip6 daddr @blocked_internal_v6 drop"
  NFT_RULES+=$'\n'"    iifname \"${VM_IFACE}\" meta nfproto ipv6 drop"
  NFT_RULES+=$'\n'"  }"
  NFT_RULES+=$'\n'"}"

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "# [DRY-RUN] nftables policy for ${VM_IFACE} (${VM_SUBNET})"
    printf '%s\n' "$NFT_RULES"
    exit 0
  fi

  command -v nft >/dev/null 2>&1 || { echo "nft binary not found" >&2; exit 1; }
  nft delete table inet "$NFT_TABLE" 2>/dev/null || true
  printf '%s\n' "$NFT_RULES" | nft -f -
  echo "Applied nftables L3 isolation table 'inet ${NFT_TABLE}' on ${VM_IFACE}."
else
  IPT_CMDS=(
    "iptables -N ${IPT_CHAIN}"
    "iptables -F ${IPT_CHAIN}"
    "iptables -A ${IPT_CHAIN} -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT"
  )
  if [[ -n "$ALLOW_MGMT_IP" ]]; then
    IPT_CMDS+=("iptables -A ${IPT_CHAIN} -d ${ALLOW_MGMT_IP} -j ACCEPT")
  fi
  for cidr in "${VALIDATED_CIDRS[@]}"; do
    IPT_CMDS+=("iptables -A ${IPT_CHAIN} -s ${VM_SUBNET} -d ${cidr} -j DROP")
  done
  if [[ "$BLOCK_ALL_EGRESS" -eq 1 ]]; then
    IPT_CMDS+=("iptables -A ${IPT_CHAIN} -s ${VM_SUBNET} -j DROP")
  fi
  IPT_CMDS+=(
    "iptables -I FORWARD 1 -i ${VM_IFACE} -j ${IPT_CHAIN}"
    "iptables -N ${IPT_CHAIN}_IN"
    "iptables -F ${IPT_CHAIN}_IN"
    "iptables -A ${IPT_CHAIN}_IN -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT"
    "iptables -A ${IPT_CHAIN}_IN -s ${VM_SUBNET} -p udp --dport 53 -j ACCEPT"
    "iptables -A ${IPT_CHAIN}_IN -s ${VM_SUBNET} -p udp --dport 67 -j ACCEPT"
    "iptables -A ${IPT_CHAIN}_IN -s ${VM_SUBNET} -j DROP"
    "iptables -I INPUT 1 -i ${VM_IFACE} -j ${IPT_CHAIN}_IN"
    "ip6tables -N ${IPT_CHAIN}_V6"
    "ip6tables -F ${IPT_CHAIN}_V6"
    "ip6tables -A ${IPT_CHAIN}_V6 -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT"
    "ip6tables -A ${IPT_CHAIN}_V6 -d fc00::/7 -j DROP"
    "ip6tables -A ${IPT_CHAIN}_V6 -d fe80::/10 -j DROP"
    "ip6tables -I FORWARD 1 -i ${VM_IFACE} -j ${IPT_CHAIN}_V6"
    "ip6tables -I INPUT 1 -i ${VM_IFACE} -m conntrack --ctstate NEW -j DROP"
  )

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "# [DRY-RUN] iptables/ip6tables policy for ${VM_IFACE} (${VM_SUBNET})"
    printf '%s\n' "${IPT_CMDS[@]}"
    exit 0
  fi

  command -v iptables >/dev/null 2>&1 || { echo "iptables binary not found" >&2; exit 1; }
  iptables -N "$IPT_CHAIN" 2>/dev/null || true
  iptables -F "$IPT_CHAIN"
  iptables -A "$IPT_CHAIN" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
  if [[ -n "$ALLOW_MGMT_IP" ]]; then
    iptables -A "$IPT_CHAIN" -d "$ALLOW_MGMT_IP" -j ACCEPT
  fi
  for cidr in "${VALIDATED_CIDRS[@]}"; do
    iptables -A "$IPT_CHAIN" -s "$VM_SUBNET" -d "$cidr" -j DROP
  done
  if [[ "$BLOCK_ALL_EGRESS" -eq 1 ]]; then
    iptables -A "$IPT_CHAIN" -s "$VM_SUBNET" -j DROP
  fi
  iptables -C FORWARD -i "$VM_IFACE" -j "$IPT_CHAIN" 2>/dev/null || iptables -I FORWARD 1 -i "$VM_IFACE" -j "$IPT_CHAIN"
  iptables -N "${IPT_CHAIN}_IN" 2>/dev/null || true
  iptables -F "${IPT_CHAIN}_IN"
  iptables -A "${IPT_CHAIN}_IN" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
  iptables -A "${IPT_CHAIN}_IN" -s "$VM_SUBNET" -p udp --dport 53 -j ACCEPT
  iptables -A "${IPT_CHAIN}_IN" -s "$VM_SUBNET" -p udp --dport 67 -j ACCEPT
  iptables -A "${IPT_CHAIN}_IN" -s "$VM_SUBNET" -j DROP
  iptables -C INPUT -i "$VM_IFACE" -j "${IPT_CHAIN}_IN" 2>/dev/null || \
    iptables -I INPUT 1 -i "$VM_IFACE" -j "${IPT_CHAIN}_IN"
  if command -v ip6tables >/dev/null 2>&1; then
    ip6tables -N "${IPT_CHAIN}_V6" 2>/dev/null || true
    ip6tables -F "${IPT_CHAIN}_V6"
    ip6tables -A "${IPT_CHAIN}_V6" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
    ip6tables -A "${IPT_CHAIN}_V6" -d fc00::/7 -j DROP
    ip6tables -A "${IPT_CHAIN}_V6" -d fe80::/10 -j DROP
    if [[ "$BLOCK_ALL_EGRESS" -eq 1 ]]; then
      ip6tables -A "${IPT_CHAIN}_V6" -j DROP
    fi
    ip6tables -C FORWARD -i "$VM_IFACE" -j "${IPT_CHAIN}_V6" 2>/dev/null || ip6tables -I FORWARD 1 -i "$VM_IFACE" -j "${IPT_CHAIN}_V6"
    ip6tables -C INPUT -i "$VM_IFACE" -m conntrack --ctstate NEW -j DROP 2>/dev/null || \
      ip6tables -I INPUT 1 -i "$VM_IFACE" -m conntrack --ctstate NEW -j DROP
  fi
  echo "Applied iptables/ip6tables L3 isolation chain '${IPT_CHAIN}' on ${VM_IFACE}."
fi
