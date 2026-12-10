#!/usr/bin/env bash
# Runs one k6 level against the gateway NodePort from the "minikube" Docker network, while watching the cluster.
# Usage: bash evaluation/testing/run_k6_level.sh <label> [k6 -e flags...]
#   e.g. bash evaluation/testing/run_k6_level.sh 100 -e VUS=100
# Saves: k6-<label>.txt (k6 output), summary-<label>.json (--summary-export), watch-<label>.txt (pods -w),
#        top-<label>.txt (kubectl top pods every 15 s), pods-after-<label>.txt (restarts / OOMKilled).
set -u
LABEL=$1; shift
DIR="$(cd "$(dirname "$0")" && pwd)"
WIN_DIR="$(cygpath -w "$DIR" 2>/dev/null || echo "$DIR")"
BASE=http://192.168.49.2:30080

cd "$DIR"
echo "===== k6 level $LABEL: $(date -Iseconds)  flags: $*  BASE_URL=$BASE =====" > "k6-$LABEL.txt"
kubectl -n resqnet get pods -w > "watch-$LABEL.txt" 2>&1 &
WATCH=$!
( while true; do echo "--- $(date +%H:%M:%S)"; kubectl -n resqnet top pods 2>&1; kubectl top node 2>&1 | tail -1; sleep 15; done ) > "top-$LABEL.txt" &
TOP=$!

MSYS_NO_PATHCONV=1 docker run --rm --network minikube -v "$WIN_DIR:/work" -w /work grafana/k6:latest run \
  --no-color --quiet --summary-export "/work/summary-$LABEL.json" \
  -e BASE_URL=$BASE "$@" k6-load-test.js >> "k6-$LABEL.txt" 2>&1
CODE=$?

kill $WATCH $TOP 2>/dev/null; wait $WATCH $TOP 2>/dev/null
echo "k6 exit code: $CODE  (0 = all thresholds passed, 99 = a threshold failed, 108 = aborted by abortOnFail)" >> "k6-$LABEL.txt"
{ echo "===== after level $LABEL: $(date -Iseconds)"; kubectl -n resqnet get pods;
  echo; echo "OOMKilled / last-state reasons:";
  kubectl -n resqnet get pods -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.status.containerStatuses[0].restartCount}{"\t"}{.status.containerStatuses[0].lastState.terminated.reason}{"\n"}{end}'; } > "pods-after-$LABEL.txt" 2>&1
echo "level $LABEL done, k6 exit code $CODE"
exit $CODE
