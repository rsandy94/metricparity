#!/bin/bash
# Run a command in a private mount+PID namespace where the repo, /root, /tmp and all other runs are hidden.
# usage: sandbox.sh <run_dir> <cmd> [args...]     (installed to /opt/mp/sandbox.sh, runs as root)
set -euo pipefail
export MP_RUN="$1"; shift
exec unshare --mount --pid --fork --kill-child --mount-proc /bin/bash -c '
set -e
mount --make-rprivate /
mkdir -p /run/mp_stage && mount --bind "$MP_RUN" /run/mp_stage
i=0; for b in ${MP_BINDS:-}; do mkdir -p /run/mp_bind_$i && mount --bind "${b%%:*}" /run/mp_bind_$i; i=$((i+1)); done
for d in /home/user /root /tmp /srv/mp_runs /mnt /media; do
  [ -d "$d" ] && mount -t tmpfs -o mode=1777,size=64m tmpfs "$d"
done
mkdir -p "$MP_RUN" && mount --bind /run/mp_stage "$MP_RUN" && umount -l /run/mp_stage
i=0; for b in ${MP_BINDS:-}; do mkdir -p "${b#*:}" && mount --bind /run/mp_bind_$i "${b#*:}"; i=$((i+1)); done
cd "$MP_RUN"
exec "$@"
' sandbox "$@"
