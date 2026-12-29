#!/bin/sh
set -eu

. /scripts/shared-setup.sh
. /scripts/runner-setup.sh

trap 'exit 0' TERM
until [ -s "/credentials/$POD_NAME" ]; do
  echo "Waiting for $POD_NAME to be registered"
  sleep 5
done

set -a
. "/credentials/$POD_NAME"
set +a

rm -f "$WORKING_DIRECTORY"/*/runner*.log
cd /opt/atlassian/pipelines/runner
exec ./entrypoint.sh
