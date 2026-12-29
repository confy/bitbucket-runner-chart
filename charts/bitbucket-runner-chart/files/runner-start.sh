#!/bin/sh
set -eu

. /scripts/shared-setup.sh
. /scripts/runner-setup.sh

credentials=/credentials/$POD_NAME

trap 'exit 0' TERM
until [ -s "$credentials" ]; do
  echo "Waiting for $POD_NAME to be registered"
  sleep 5
done

registered=$(cat "$credentials")
set -a
. "$credentials"
set +a

rm -f "$WORKING_DIRECTORY"/*/runner*.log

# A runner deleted in Bitbucket retries for hours, so restart once it has been registered again.
while sleep 15; do
  [ "$(cat "$credentials")" = "$registered" ] || sh /scripts/runner-drain.sh
done &

cd /opt/atlassian/pipelines/runner
exec ./entrypoint.sh
