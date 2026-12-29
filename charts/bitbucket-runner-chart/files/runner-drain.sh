#!/bin/sh
# The runner aborts its step on SIGTERM, so wait for the step to finish first.

busy() {
  cat "$WORKING_DIRECTORY"/*/runner*.log 2>/dev/null |
    grep -a 'Setting runner state to' | tail -n 1 | grep -q 'to executing step' && return 0
  for docker in "$WORKING_DIRECTORY"/*/docker; do
    [ -n "$("$docker" ps -q 2>/dev/null)" ] && return 0
  done
  return 1
}

while busy; do sleep 2; done
pkill -TERM java || true
