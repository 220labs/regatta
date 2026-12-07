#!/bin/bash
# Provision a shared Linux runner guest/host for rootless Podman CI containers.
# A runner is a container in one shared Linux VM or host, never a VM per runner.
# Usage (as root on the Linux guest/host, cifence.nft on stdin):
#   sudo bash guest-provision.sh "<ssh_public_key_line>" < cifence.nft
set -euo pipefail

pubkey=${1:-}
nft_body=$(cat)

[ "$(uname -s)" = "Linux" ] || { echo "guest-provision: Linux only" >&2; exit 2; }
[ "$(id -u)" -eq 0 ] || { echo "guest-provision: run as root (sudo)" >&2; exit 2; }

if [ -z "$pubkey" ] || [ "$(printf '%s\n' "$pubkey" | grep -c '')" -ne 1 ] || \
   ! printf '%s\n' "$pubkey" | grep -Eq '^(ssh-(ed25519|rsa)|ecdsa-sha2-nistp(256|384|521)|sk-(ssh-ed25519|ecdsa-sha2-nistp256)@openssh\.com) [A-Za-z0-9+/]+=*( [^[:cntrl:]]*)?$'; then
  echo "guest-provision: valid single-line ssh public key required" >&2
  exit 2
fi
printf '%s\n' "$nft_body" | grep -q 'table inet cifence' || {
  echo "guest-provision: cifence nftables ruleset required on stdin" >&2
  exit 2
}

installed() {
  dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q ' ok installed$'
}

missing=()
for pkg in podman uidmap slirp4netns passt nftables lsof; do
  if ! installed "$pkg"; then
    missing+=("$pkg")
  fi
done
if [ "${#missing[@]}" -gt 0 ]; then
  DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 update -q </dev/null
  DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 install -y -q "${missing[@]}" </dev/null
fi

if ! getent group ci >/dev/null 2>&1; then
  groupadd ci
fi
if ! getent passwd ci >/dev/null 2>&1; then
  useradd -m -g ci -s /bin/bash ci
fi

for g in $(id -nG ci); do
  case "$g" in
    sudo|admin|wheel|adm)
      echo "guest-provision: user ci belongs to admin group $g: refused" >&2
      exit 2
      ;;
  esac
done

next_subid_start() {
  file=$1
  touch "$file"
  awk -F: 'BEGIN { max = 100000 } /^[^:]+:[0-9]+:[0-9]+/ { e = $2 + $3; if (e > max) max = e } END { print max }' "$file"
}

if ! grep -q '^ci:' /etc/subuid 2>/dev/null; then
  start_uid=$(next_subid_start /etc/subuid)
  printf 'ci:%s:65536\n' "$start_uid" >> /etc/subuid
fi
if ! grep -q '^ci:' /etc/subgid 2>/dev/null; then
  start_gid=$(next_subid_start /etc/subgid)
  printf 'ci:%s:65536\n' "$start_gid" >> /etc/subgid
fi

mkdir -p /etc/systemd/system/user@.service.d
cat > /etc/systemd/system/user@.service.d/delegate.conf <<'CONF'
[Service]
Delegate=cpu cpuset io memory pids
CONF

# The key is written as ci, never by root into ci's home: ci owns that folder, so a link it left there
# (authorized_keys -> /etc/shadow) would turn a root chown or append on a re-provision onto that file, as
# wharf's runner-user refuses too (runner-add's landing review). A link or a foreign owner is refused.
for p in /home/ci /home/ci/.ssh /home/ci/.ssh/authorized_keys; do
  if [ -L "$p" ]; then
    echo "guest-provision: $p is a link: refused, nothing written" >&2
    exit 2
  fi
  if [ -e "$p" ] && [ "$(stat -c %U "$p")" != ci ]; then
    echo "guest-provision: $p is not owned by ci: refused, nothing written" >&2
    exit 2
  fi
done
chmod 0750 /home/ci   # after the link and owner refusals above, so a refused run changed nothing
runuser -u ci -- env CI_PUBKEY="$pubkey" CI_SSH=/home/ci/.ssh sh -c 'umask 077
mkdir -p "$CI_SSH"
touch "$CI_SSH/authorized_keys"
chmod 0700 "$CI_SSH"
chmod 0600 "$CI_SSH/authorized_keys"
grep -qxF "$CI_PUBKEY" "$CI_SSH/authorized_keys" || printf "%s\n" "$CI_PUBKEY" >> "$CI_SSH/authorized_keys"' </dev/null

printf '%s\n' "$nft_body" > /etc/cifence.nft
chmod 0644 /etc/cifence.nft
nft -c -f /etc/cifence.nft

# The fence loads by itself: cifence.nft deletes and remakes its own table and touches no other.
# The host's /etc/nftables.conf is never loaded or reloaded here: Ubuntu's starts with `flush
# ruleset`, which would also drop every table it does not name (Tailscale's, Podman's, Docker's,
# a NAT table added at run time). An include an earlier version of this script added there is
# taken out without reloading that file. A restart of nftables.service (which flushes) restarts
# the fence after it (PartOf, After), and with it the runners (their Requires=), cutting in-flight jobs;
# a reload of it reloads the fence alone (ReloadPropagatedFrom).
if [ -f /etc/nftables.conf ] && grep -qE '^[[:space:]]*include "/etc/cifence\.nft"[[:space:]]*$' /etc/nftables.conf; then
  nftconf=$(mktemp /etc/nftables.conf.XXXXXX)
  trap 'rm -f "$nftconf"' EXIT
  grep -vE '^[[:space:]]*include "/etc/cifence\.nft"[[:space:]]*$' /etc/nftables.conf > "$nftconf" || true
  chmod 0644 "$nftconf"
  mv "$nftconf" /etc/nftables.conf
fi
cat > /etc/systemd/system/cifence.service <<'UNIT'
[Unit]
Description=Egress fence for the rootless CI runner user ci
After=nftables.service
PartOf=nftables.service
ReloadPropagatedFrom=nftables.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/cifence.nft
ExecReload=/usr/sbin/nft -f /etc/cifence.nft

[Install]
WantedBy=multi-user.target
UNIT

ci_uid=$(id -u ci)
mkdir -p "/etc/systemd/system/user@${ci_uid}.service.d"
cat > "/etc/systemd/system/user@${ci_uid}.service.d/cifence.conf" <<'UNIT'
[Unit]
Requires=cifence.service
After=cifence.service
UNIT

systemctl daemon-reload
systemctl enable cifence.service
# reload, never restart: user@<ci uid> Requires= the fence, so a restart would restart the runners and cut every
# in-flight job on a re-provision (finish review); an inactive fence starts
systemctl reload-or-restart cifence.service
loginctl enable-linger ci
systemctl set-property "user-${ci_uid}.slice" CPUWeight=20 >/dev/null 2>&1 || true
echo "guest-provision: ci, podman, linger, authorized_keys, and inet cifence ready"
