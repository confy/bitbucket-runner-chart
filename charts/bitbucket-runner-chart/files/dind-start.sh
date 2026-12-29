#!/bin/sh
set -eu

. /scripts/shared-setup.sh
. /scripts/dind-setup.sh

if [ "$PRUNE_ABOVE_GIB" -gt 0 ]; then
  while sleep 3600; do
    [ "$(du -sm /var/lib/docker | cut -f1)" -gt $((PRUNE_ABOVE_GIB * 1024)) ] && docker image prune -af
  done &
fi

set -- dockerd --host=unix:///var/run/docker.sock "$@"
if [ ! -f /sys/fs/cgroup/cgroup.controllers ]; then
  exec dockerd-entrypoint.sh "$@"
fi

# Privileged containers see the node's cgroup root, so dockerd would run builds outside the pod's limits.
unshare --help 2>&1 | grep -q -- --cgroup || apk add --no-cache util-linux-misc
exec unshare --cgroup sh -euc '
  umount /sys/fs/cgroup
  mount -t cgroup2 cgroup2 /sys/fs/cgroup
  exec dockerd-entrypoint.sh "$@"' sh "$@"
