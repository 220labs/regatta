"""Render an image bake without running it: reuse --runner seed's local ref, lockfiles and tool pins.

The resulting script builds on its native architecture. Incus imports a cloud-init container;
GCE captures a dedicated existing image builder (never a rented runner, never one created here).
The owner installs the weekly timer. A bake is live at once: it moves the pool's own Incus alias, or adds the
GCE family's newest image, keeping the one before for a rollback; a pool's image name changes with --garm apply.
"""
import base64
import json
from pathlib import Path
import re
import shlex
import subprocess
import time


BUILD = r'''#!/bin/bash
set -euo pipefail
cd -- "$(dirname "$0")"
# Root runs this weekly: a folder another login may write, or a link in it, would hand that login root.
# Judged before image.env is sourced (it is shell); opt and site are the image's own trees, left by a
# bake that died, and go before they are read. POSIX -perm forms: BSD find refuses GNU's /022, and a
# find that fails refuses too, never an empty answer read as a clean folder.
if [ "$(id -u)" = 0 ]; then
  bad=$(find . \( -path ./opt -o -path ./site \) -prune -o \
    \( -type l -o ! -uid 0 -o -perm -020 -o -perm -002 \) -print -quit) ||
    { echo "refused: $PWD unreadable" >&2; exit 2; }
  [ -z "$bad" ] || { echo "refused: $PWD must be root's alone (chown -R root:root, chmod -R go-w; no links)" >&2; exit 2; }
fi
. ./image.env
if [ "${1:-}" != --apply ]; then
  echo "plan: verify runner; bake tools, locks and seed; export $kind $arch image $image"
  echo "GCE uses an existing dedicated builder; the bake is live at once, the previous image kept"
  exit 0
fi
if [ -n "${CLAUDE_UNATTENDED:-}${REGATTA_UNATTENDED:-}${AUTOFINISH_CALLER_UNATTENDED:-}${CODEX_THREAD_ID:-}" ]; then
  echo 'sessions render image plans; the installed timer or owner runs the bake' >&2; exit 2
fi
case $(uname -m) in aarch64|arm64) native=arm64 ;; x86_64) native=amd64 ;; *) exit 2 ;; esac
[ "$native" = "$arch" ] || { echo "bake $arch on its native host" >&2; exit 2; }
exec 9>image.lock
flock -n 9 || exit 0
curl --retry 3 -fsSL "$runner_url" -o runner.tar.gz.new
echo "$runner_sha  runner.tar.gz.new" | sha256sum -c -
mv runner.tar.gz.new runner.tar.gz
# The tag carries the pool: another pool's bake of this architecture may run beside this one.
tag="localhost/garm-bake-$arch-$pool"
podman build --no-cache -t "$tag" -f Containerfile .
ctr=$(podman create "$tag")
# Each week's build untags the last one: prune the dangling runner images root's store keeps.
cleanup() { podman rm -f "$ctr" >/dev/null || true; podman image prune -f --filter label=ci-provider.runner >/dev/null || true; }
trap cleanup EXIT
if [ "$kind" = incus ]; then
  podman export "$ctr" -o rootfs.tar
  tar -czf metadata.tar.gz metadata.yaml templates
  candidate="$image-$(date -u +%Y%m%d%H%M%S)"
  incus image import metadata.tar.gz rootfs.tar --project "$project" --alias "$candidate"
  # `incus query` takes the project in the path: it refuses --project.
  fingerprint=$(incus query "/1.0/images/aliases/$candidate?project=$project" | jq -er .target)
  if incus query "/1.0/images/aliases/$image?project=$project" >/dev/null 2>&1; then
    incus query -X PUT "/1.0/images/aliases/$image?project=$project" \
      -d "{\"description\":\"\",\"target\":\"$fingerprint\"}" >/dev/null
  else
    incus image alias create "$image" "$fingerprint" --project "$project"
  fi
  # Keep this bake and the one before it (a rollback); older candidates and their images go.
  incus query "/1.0/images/aliases?project=$project&recursion=1" |
    jq -r --arg p "$image-" '[.[] | select(.name | test("^" + $p + "[0-9]{14}$"))] | sort_by(.name) | reverse | .[2:][] | "\(.name) \(.target)"' |
    while read -r old target; do
      incus image alias delete "$old" --project "$project"
      [ "$target" = "$fingerprint" ] || incus image delete "$target" --project "$project" || true
    done
else
  : "${GCE_BUILDER:?existing clean image-builder VM, never a runner}"
  : "${GCE_IMAGE_PROJECT:?dedicated image project}"
  : "${GCE_ZONE:?the builder zone}"
  [ "$GCE_IMAGE_PROJECT" = "$image_project" ] || { echo 'image project differs from the pool image' >&2; exit 2; }
  # Every GCE pool's weekly unit fires at once against this one builder, and image.lock is per
  # context: wait for the builder (blocking, so each pool still bakes), never share its disk.
  lockdir=${GARM_BAKE_LOCK_DIR:-/run/garm-images}
  mkdir -p "$lockdir"
  exec 8>"$lockdir/builder-$GCE_BUILDER.lock"
  flock 8
  gcloud compute instances start --project "$GCE_IMAGE_PROJECT" --zone "$GCE_ZONE" "$GCE_BUILDER" --quiet
  # A failed step stops the builder too: it bills while it runs.
  trap 'cleanup; gcloud compute instances stop --project "$GCE_IMAGE_PROJECT" --zone "$GCE_ZONE" "$GCE_BUILDER" --quiet || true' EXIT
  rm -rf opt site  # a run that died here earlier: podman cp would nest into what it left
  podman cp "$ctr:/opt" ./opt
  # The kick socket's websockets sits in the system site-packages, outside /opt.
  site=$(podman run --rm "$tag" python3 -c 'import site; print(site.getsitepackages()[0])')
  mkdir -p "./site$site"
  podman cp "$ctr:$site/websockets" "./site$site/websockets"
  tar -cf cache.tar opt
  tar -cf site.tar -C site .
  rm -rf opt site
  # prepare.sh's `cloud-init clean` makes the builder new host keys at each start, and sshd may not
  # listen yet when start returns: wait for it, never pinning last week's key.
  ssh_opts=(--project "$GCE_IMAGE_PROJECT" --zone "$GCE_ZONE" --strict-host-key-checking=no)
  for _ in $(seq 1 30); do
    gcloud compute ssh "${ssh_opts[@]}" "$GCE_BUILDER" --command=true && break
    sleep 10
  done
  gcloud compute scp "${ssh_opts[@]}" \
    cache.tar site.tar prepare.sh packages.sh garm-poweroff.service garm-poweroff.timer "$GCE_BUILDER:"
  gcloud compute ssh "${ssh_opts[@]}" "$GCE_BUILDER" \
    --command='sudo bash packages.sh && sudo bash prepare.sh'
  gcloud compute instances stop --project "$GCE_IMAGE_PROJECT" --zone "$GCE_ZONE" "$GCE_BUILDER" --quiet
  gcloud compute images create "$family-$(date -u +%Y%m%d%H%M%S)" \
    --project "$GCE_IMAGE_PROJECT" --source-disk "$GCE_BUILDER" --source-disk-zone "$GCE_ZONE" \
    --family "$family" --architecture "$gce_arch" --guest-os-features=GVNIC,UEFI_COMPATIBLE --quiet
  # Keep the family's two newest images (the pool's and a rollback); older ones bill for storage.
  gcloud compute images list --project "$GCE_IMAGE_PROJECT" --filter="family=$family" \
      --sort-by=~creationTimestamp --format='value(name)' | tail -n +3 |
    while read -r old; do
      gcloud compute images delete "$old" --project "$GCE_IMAGE_PROJECT" --quiet
    done
fi
'''

# An idle guest must not upgrade itself under a job, and /tmp stays on disk: the RAM need R6 sums was
# measured on runners whose /tmp is (a tmpfs counts as memory).
MASKED = "apt-daily.timer apt-daily-upgrade.timer unattended-upgrades.service tmp.mount"

PREPARE = '''#!/bin/bash
set -euo pipefail
# The builder is reused weekly: last week's tools and caches go before this week's land.
rm -rf /opt/garm-runner /opt/garm-runner-archive /opt/regatta-linux
tar -xf cache.tar -C /
tar -xf site.tar -C /
python3 -c 'from websockets.sync.client import connect'
install -m 644 garm-poweroff.service garm-poweroff.timer /etc/systemd/system/
systemctl enable garm-poweroff.timer
export DEBIAN_FRONTEND=noninteractive
apt-get -o DPkg::Lock::Timeout=300 update -qq  # packages.sh cleared the lists
apt-get -o DPkg::Lock::Timeout=300 install -y -qq nftables
/opt/garm-runner/bin/installdependencies.sh
# The cloud image's LXD installer gives its group root, and a job must not have it (R22's timer is root's).
apt-get -o DPkg::Lock::Timeout=300 purge -y -qq lxd-installer
systemctl mask %s
rm -f /opt/garm-runner/.runner /opt/garm-runner/.credentials /opt/garm-runner/.credentials_rsaparams
rm -f cache.tar site.tar prepare.sh packages.sh garm-poweroff.service garm-poweroff.timer
cloud-init clean --logs --machine-id
''' % MASKED


def bake_place(ci, doc, pool, provider, install_dir):
    """The folder root's weekly unit runs image.sh from, refused where the bake would undo another's."""
    # Each bake keeps its image and the one before it (a rollback). Two pools baking into one GCE family
    # or one Incus alias would each prune the other's: the week's second bake deletes the rollback. A disabled
    # pool counts too: its installed weekly unit bakes on (image.sh never reads the pools file).
    kind, project = provider["kind"], provider.get("project_name", "default")
    for other in doc["pools"]:
        theirs = doc["providers"][doc["hosts"][other["host"]]["provider"]]
        if (other["name"] != pool["name"] and other.get("image") == pool["image"]
                and theirs["kind"] == kind and theirs.get("project_name", "default") == project):
            raise ci.Refusal("pools %s and %s bake into one image (%s): give each pool its own family or alias"
                             % (pool["name"], other["name"], pool["image"]))
    # The weekly unit runs image.sh as root from the folder the owner installs, never the render folder.
    place = Path(install_dir or "/opt/garm-images/%s" % pool["name"])
    if not place.is_absolute():
        raise ci.Refusal("--install-dir must be absolute: %s" % place)
    return place


def render(ci, repo, doc, name, out, dry=False, install_dir=None):
    pool = next((p for p in doc["pools"] if p["name"] == name), None)
    if pool is None:
        raise ci.Refusal("unknown image pool: %s" % name)
    provider = doc["providers"][doc["hosts"][pool["host"]]["provider"]]
    arch, kind = pool["os_arch"], provider["kind"]
    install_dir = bake_place(ci, doc, pool, provider, install_dir)
    if kind == "incus" and provider.get("instance_type", "container") != "container":
        # The bake imports a container rootfs and moves the pool's alias: a VM pool would fail every create.
        raise ci.Refusal("Incus image bake makes container images; %s's provider runs virtual machines" % name)
    image_project, family = "", ""
    if kind == "gcp":
        match = re.fullmatch(r"projects/([a-z][a-z0-9-]+)/global/images/family/([a-z][a-z0-9-]+)", pool["image"])
        if not match:
            raise ci.Refusal("GCE image bake needs projects/PROJECT/global/images/family/FAMILY in the pool")
        image_project, family = match.groups()
    base = Path(ci.MOD) / "templates" / "runner"
    runner_url = ci.RUNNER_LINUX_ARM64_URL if arch == "arm64" else ci.RUNNER_LINUX_X64_URL
    runner_sha = ci.RUNNER_LINUX_ARM64_SHA256 if arch == "arm64" else ci.RUNNER_LINUX_X64_SHA256
    ctr, entry, _, _ = ci.linux_files(doc["repository"], name, ("3", "12g"), repo)
    # The same OS packages as the existing runner image, without keeping two package lists.
    packages = ctr.split("RUN apt-get update", 1)[1].split("\nRUN useradd", 1)[0]
    packages = "apt-get update" + packages.split("\n#", 1)[0].replace("\\\n", "\n")
    packages = packages.replace("\n    ", " ").replace("apt-get ", "apt-get -o DPkg::Lock::Timeout=300 ")
    additions = '''
USER root
WORKDIR /
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \\
    systemd systemd-sysv systemd-resolved cloud-init sudo netplan.io iproute2 nftables && \\
    systemctl --root=/ preset-all && \\
    systemctl --root=/ enable systemd-networkd.service systemd-resolved.service && \\
    systemctl --root=/ mask %s && \\
    mv /runner/actions-runner /opt/garm-runner && \\
    userdel runner && rm -rf /runner && \\
    truncate -s 0 /etc/machine-id && rm -f /var/lib/dbus/machine-id && \\
    rm -rf /var/lib/cloud/* /var/log/* /var/lib/apt/lists/*
RUN echo '%s' > /opt/garm-runner-archive
COPY garm-fence.nft /opt/garm-fence.nft
COPY resolv.conf /etc/resolv.conf
ENTRYPOINT []
CMD ["/sbin/init"]
''' % (MASKED, runner_url.rsplit("/", 1)[1])
    metadata = {"architecture": "aarch64" if arch == "arm64" else "x86_64", "creation_date": int(time.time()),
                "properties": {"description": "GARM cached CI runner", "os": "Ubuntu", "release": "26.04"},
                "templates": {"/var/lib/cloud/seed/nocloud-net/" + n:
                              {"when": ["create", "copy"], "template": n + ".tpl",
                               # pongo2 strings take only \" and \\: a default with a newline lives here.
                               "properties": {"default": "#cloud-config\n{}\n"}}
                              for n in ("user-data", "meta-data", "network-config")}}
    files = {"Containerfile": ctr + additions, "entry.sh": entry, "image.sh": BUILD,
             "image.env": "\n".join(k + "=" + shlex.quote(v) for k, v in
                                     {"arch": arch, "kind": kind, "pool": name, "image": pool["image"],
                                      "project": provider.get("project_name", "default"),
                                      "image_project": image_project, "family": family,
                                      "gce_arch": "ARM64" if arch == "arm64" else "X86_64",
                                      "runner_url": runner_url, "runner_sha": runner_sha}.items()) + "\n",
             "metadata.yaml": json.dumps(metadata, indent=2) + "\n",
             "resolv.conf": "nameserver 127.0.0.53\n",
             "templates/user-data.tpl": '{{ config_get("user.user-data", properties.default) }}\n',
             "templates/meta-data.tpl": 'instance-id: {{ instance.name }}\nlocal-hostname: {{ instance.name }}\n',
             "templates/network-config.tpl": "version: 2\nethernets:\n  eth0:\n    dhcp4: true\n",
             "packages.sh": "#!/bin/bash\nset -euo pipefail\n" + packages + "\n",
             "prepare.sh": PREPARE, "runner-install.sh.tmpl": (base / "garm-install.sh.tmpl").read_text(),
             "extra-specs.json": json.dumps(dict(pool.get("extra_specs", {}), disable_updates=True,
                 runner_install_template=base64.b64encode((base / "garm-install.sh.tmpl").read_bytes()).decode()),
                 indent=2) + "\n",
             "garm-fence.nft": (base / "garm-fence.nft").read_text(),
             "garm-poweroff.service": (base / "garm-poweroff.service").read_text(),
             "garm-poweroff.timer": (base / "garm-poweroff.timer").read_text(),
             "image-rebuild-%s.service" % name: (
                 # Only a GCE bake reads the builder's values: systemd fails a unit whose file is missing.
                 "[Service]\nType=oneshot\nTimeoutStartSec=3600\n%sExecStart=%s/image.sh --apply\n"
                 % ("EnvironmentFile=/etc/garm-images.env\n" if kind == "gcp" else "", install_dir)),
             "image-rebuild-%s.timer" % name: "[Timer]\nOnCalendar=weekly\nPersistent=true\n[Install]\nWantedBy=timers.target\n"}
    # Dry means no output directory, bundle, archive, fetch, build or remote call.
    if dry:
        print("image %s (%s/%s): %s" % (name, kind, arch, ", ".join(sorted(files))))
        return 0
    root = Path(out)
    root.mkdir(parents=True, exist_ok=True)
    tip = subprocess.check_output(["git", "-C", repo, "rev-parse", ci.SEED_REF + "^{commit}"],
                                  text=True, stdin=subprocess.DEVNULL, timeout=30).strip()
    subprocess.run(["git", "-C", repo, "bundle", "create", str(root.absolute() / "seed.bundle"), ci.SEED_REF],
                   check=True, stdin=subprocess.DEVNULL, timeout=120)
    held = subprocess.check_output(["git", "bundle", "list-heads", str(root.absolute() / "seed.bundle")],
                                   text=True, stdin=subprocess.DEVNULL, timeout=30).split()[0]
    if held != tip:
        raise ci.Refusal("seed ref moved during image render; render again")
    locks = ci.lock_tar(repo, tip)
    if locks is None:
        raise ci.Refusal("seed lockfiles unreadable")
    files["seed.tip"] = tip + "\n"
    for filename, content in files.items():
        path = root / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        path.chmod(0o755 if filename.endswith(".sh") else 0o644)
    (root / "locks.tar").write_bytes(locks[0])
    print("image context %s; build locally with image.sh --apply after reviewing the plan" % root)
    return 0
