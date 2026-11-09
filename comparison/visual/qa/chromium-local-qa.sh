#!/bin/sh
# Local generated HTML QA only; the enclosing execution sandbox remains active.
# Archify owns per-run profiles. These XDG paths keep crash metadata writable.
mkdir -p /tmp/harness-chrome-config /tmp/harness-chrome-cache
has_profile=0
for arg in "$@"; do
  case "$arg" in --user-data-dir=*) has_profile=1;; esac
done
if [ "$has_profile" = 0 ]; then
  task_profile=$(mktemp -d /tmp/harness-chrome.XXXXXX)
  set -- "--user-data-dir=$task_profile" "$@"
fi
exec env XDG_CONFIG_HOME=/tmp/harness-chrome-config XDG_CACHE_HOME=/tmp/harness-chrome-cache /usr/lib/chromium/chromium --no-sandbox --disable-background-networking --disable-component-update --disable-sync --no-first-run --no-default-browser-check --disable-dev-shm-usage --disable-crash-reporter --disable-breakpad "$@"
