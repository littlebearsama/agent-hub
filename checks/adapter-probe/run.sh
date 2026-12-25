#!/bin/bash
# A disposable, network-isolated Gateway. No access to the owner's HOME or actual profile.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
runtime=$(dirname "$(readlink -f "$HOME/.local/bin/openclaw")")
test -f "$runtime/lib/node_modules/openclaw/openclaw.mjs"
bridge=$(mktemp -d)
cleanup() {
  if [[ -n ${browser:-} ]]; then
    kill "$browser" 2>/dev/null || true
  fi
  rm -rf "$bridge"
}
trap cleanup EXIT
if [[ ${OFFICE_MODEL_PREVIEW:-} == 1 ]]; then
  python3 -c 'import json,sys;print(json.dumps(json.load(sys.stdin)["report"]))' \
    <"$HOME/.openclaw-agenthub/hub-office-models.json" >"$bridge/report.json"
fi
if [[ ${OFFICE_RETRY_TEST:-} == patched ]]; then
  python3 ../../scripts/office_ui.py "$runtime/lib/node_modules/openclaw/dist/control-ui" "$bridge/ui"
fi
if [[ ${1:-} == --browser ]]; then
  "$runtime/bin/node" browser.cjs "$bridge" &
  browser=$!
fi
bwrap --bind "$bridge" /bridge --ro-bind "$PWD/../../templates/hub-office" /office --unshare-all --die-with-parent --new-session --clearenv \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --ro-bind /etc/hosts /etc/hosts --ro-bind /etc/passwd /etc/passwd --ro-bind /etc/group /etc/group \
  --dev /dev --proc /proc --tmpfs /tmp --tmpfs /work --dir /work/home \
  --ro-bind "$runtime/bin/node" /local/node --ro-bind "$runtime/lib/node_modules/openclaw" /work/node_modules/openclaw \
  --ro-bind "$PWD" /probe --setenv HOME /work/home --setenv PATH /local:/usr/bin:/bin \
  --setenv AGENTHUB_ISOLATED_PROBE 1 --setenv OPENCLAW_NO_RESPAWN 1 --setenv LANG C.UTF-8 --chdir /work /bin/bash -ec '
    mkdir -p home/.openclaw-agenthub/extensions/lab
    cp /probe/package.json /probe/index.mjs /probe/openclaw.plugin.json home/.openclaw-agenthub/extensions/lab/
    cp -r /office home/.openclaw-agenthub/extensions/hub-office
    cp /probe/config.json home/.openclaw-agenthub/openclaw.json
    if test -d /bridge/ui; then
      sed -i "s|\"controlUi\": {|\"controlUi\": { \"root\": \"/bridge/ui\",|" home/.openclaw-agenthub/openclaw.json
    fi
    node /probe/seed.mjs
    for pass in first restart; do
      node node_modules/openclaw/openclaw.mjs --profile agenthub gateway run --port 47990 > /tmp/gateway.log 2>&1 &
      pid=$!
      trap "kill $pid 2>/dev/null || true" EXIT
      for i in {1..80};do
        if curl -fsS http://127.0.0.1:47990/readyz >/dev/null 2>&1;then
          timeout 50 node /probe/client.mjs "$pass" || { tail -22 /tmp/gateway.log; exit 1; }
          if [[ $pass == first ]]; then
            kill "$pid"
            wait "$pid" || true
            continue 2
          fi
          if test -e /bridge/browser; then
            socat UNIX-LISTEN:/bridge/gateway.sock,fork,mode=600 TCP:127.0.0.1:47990 &
            for i in {1..120}; do test -e /bridge/done && exit 0; sleep .5; done
            exit 1
          fi
          exit 0
        fi
        kill -0 $pid 2>/dev/null || break
        sleep .5
      done
      tail -22 /tmp/gateway.log; exit 1
    done'

if [[ -n ${browser:-} ]]; then wait "$browser"; unset browser; fi
