#!/usr/bin/env bash
# run_test_cluster.sh — run the FULL GCW test suite on the k3s cluster.
#
# Owner directive 2026-12-14: full suites NEVER run on the dev box again.
# Evidence (systemd-oomd journal): on 2026-12-14 01:00:17 the VS Code scope
# was killed (405 processes) and at 01:24:39 the zcode scope (717 processes)
# while a full suite ran locally — the box sits chronically near the oomd
# threshold (memory+swap > 70%) and /tmp tmpfs amplifies the pressure.
# CR-036's "watch RAM" is not enough: the watch has to be structural.
#
# Environment contract of the job (probes 2026-12-14, honest deltas vs the
# dev box):
#   - the source arrives as a `git bundle` (--all HEAD) — the job's tree is
#     a REAL git repo at the pinned commit (tests run `git -C <root>`); the
#     bundle + wheels are pushed in with `kubectl cp`; no git history is
#     fetched over the network, no credentials ride the job;
#   - `apt-get install git make util-linux` — the suite shells out to git
#     and make; python:3.12-slim ships neither; egress is proven by the
#     cluster's own image pulls;
#   - a /usr/bin/python3 shim — subprocess envs scrub PATH, the official
#     image keeps python3 in /usr/local/bin;
#   - the SUITE RUNS AS A NON-ROOT USER (setpriv): the box runs as uid-1000,
#     and several tests exercise permission-denial semantics (chmod'd
#     read-only .git trees, unreadable fake /proc entries) that root
#     silently ignores — as root those tests fail;
#   - PRIVILEGED container: the runtime (k3s/containerd,
#     apparmor cri-containerd.apparmor.d) denies SIGKILL to child processes
#     under every profile tried (default + Unconfined, both nodes); the
#     cascade ledger tests legitimately kill children (mutation-pinned
#     batch reaper) and are not skippable. The job lives minutes, carries
#     no secrets, self-cleans. SRE follow-up: a dedicated test namespace
#     with a relaxed profile or a pre-baked test image (ghcr pulls are
#     broken in this cluster — no working pull secret on pods).
#
# Usage: scripts/ci/run_test_cluster.sh [--commit <sha>] [--namespace <ns>] [--keep]
#   --commit <sha>   commit to test (default: HEAD)
#   --namespace <ns> target namespace (default: release-pipeline — node-cached images)
#   --keep           keep the job for debugging (default: delete after the verdict)
#
# Requires: kubectl (the operator host provides it on PATH) and KUBECONFIG
# exported to the cluster admin's kubeconfig (not defaulted here — the
# machine path is the operator's environment, not the repo's).
# NODE optionally pins the target node (see the job spec below).
# A local .venv with pip is needed for the wheel download.
set -euo pipefail

KB=${KUBECTL:-/run/host/usr/local/bin/kubectl}
KC=${KUBECONFIG:?'export KUBECONFIG=<cluster admin kubeconfig>'}
CTX=${CTX:-k3s-agents.cluster}
NS=release-pipeline
IMAGE=${IMAGE:-python:3.12-slim}
NODE=${NODE:-}             # optional node pin (cluster topology is operator env)
KEEP=0
COMMIT=$(git rev-parse HEAD)

while [ $# -gt 0 ]; do
  case "$1" in
    --commit) COMMIT="$2"; shift 2 ;;
    --namespace) NS="$2"; shift 2 ;;
    --keep) KEEP=1; shift ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

# An empty NODE keeps the YAML valid (a blank line inside the pod spec).
NODELINE=""
[ -n "$NODE" ] && NODELINE="      nodeName: $NODE"

kc() { KUBECONFIG="$KC" "$KB" --context "$CTX" -n "$NS" "$@"; }

echo "== preflight: cluster reachable =="
kc get sa default >/dev/null 2>&1 || { echo "FATAL: cluster unreachable (ctx $CTX)" >&2; exit 1; }

WORK=$(mktemp -d /tmp/gcw-cluster-test.XXXXXX)
trap 'rm -rf "$WORK"' EXIT

echo "== source: git bundle (--all HEAD) of $COMMIT =="
git bundle create "$WORK/src.bundle" --all HEAD 2>&1 | tail -1

echo "== wheels: local download pinned to the job's python 3.12 =="
# The list mirrors requirements-dev.txt plus the extras the suite imports
# (pyyaml) and the hermes bridge package's runtime dependency (mcp);
# typing_extensions is forced because its marker (python_version < "3.13")
# evaluates against the DOWNLOADING interpreter, not the job's 3.12;
# setuptools lets pip build the bridge path requirement with
# --no-build-isolation. SYNC NOTE: update with requirements-dev.txt.
PY=${PY:-.venv/bin/python3}
"$PY" -m pip download -q -d "$WORK/wheels" \
  --only-binary=:all: --python-version 3.12 --implementation cp \
  --platform manylinux2014_x86_64 --abi cp312 \
  pytest jsonschema pyyaml typing_extensions mcp setuptools 2>&1 | tail -2
echo "wheels: $(ls "$WORK/wheels" | wc -l)"

JOB="gcw-test-$(git rev-parse --short "$COMMIT")-$(date +%s)"
echo "== job: $JOB (image $IMAGE, ns $NS, privileged) =="
# The job runs the suite ITSELF: it waits for the transferred bundle and
# wheels, then setup + pytest + exit code — all INSIDE the pod. We never
# stream a long kubectl exec at it: long exec streams die on API
# connection resets and the pod state is the single source of truth
# (twice bitten 14.12 — the exec was TERMed mid-suite while the pod was
# healthy).
kc apply -f - >/dev/null <<SPEC
apiVersion: batch/v1
kind: Job
metadata:
  name: $JOB
  labels:
    app: gcw-test-suite
    gcw-commit: $(git rev-parse --short "$COMMIT")
spec:
  backoffLimit: 0
  template:
    metadata:
      labels:
        app: gcw-test-suite
    spec:
      restartPolicy: Never
${NODELINE}
      containers:
        - name: suite
          image: $IMAGE
          securityContext:
            privileged: true
          command:
            - sh
            - -c
            - |
              set -e
              echo "== waiting for the transfer =="
              for i in \$(seq 1 60); do
                [ -f /tmp/src.bundle ] && [ -d /tmp/wheels ] && break
                sleep 3
              done
              [ -f /tmp/src.bundle ] && [ -d /tmp/wheels ] || { echo "FATAL: transfer never arrived"; exit 3; }
              echo "== setup: apt + shim + clone + deps =="
              apt-get update -qq >/dev/null
              DEBIAN_FRONTEND=noninteractive apt-get install -y -qq git make util-linux >/dev/null
              ln -sf /usr/local/bin/python3 /usr/bin/python3
              rm -rf /gcw && git clone -q /tmp/src.bundle /gcw
              cd /gcw && git checkout -q ${COMMIT}
              # two-phase install: the bridge path requirement builds with
              # --no-build-isolation, so setuptools must be IN the
              # environment first; the path requirement resolves against
              # cwd — the cd above covers it.
              python3 -m pip install -q --no-index --find-links /tmp/wheels \\
                setuptools pytest jsonschema pyyaml mcp typing_extensions
              python3 -m pip install -q --no-index --find-links /tmp/wheels \\
                --no-build-isolation -r requirements-dev.txt
              echo "== suite (non-root: chmod-denial semantics need uid!=0) =="
              id tester >/dev/null 2>&1 || useradd -d /tmp/tester-home -m tester
              # The clone belongs to root; the suite runs as tester — git
              # refuses "dubious ownership" and the cache dir is unwritable
              # unless the tree is handed over (box semantics: the tree is
              # owned by the running user).
              chown -R tester:tester /gcw
              # set +e: a RED suite must still print its summary to the pod
              # log (set -e died at the pytest line before the tail — the
              # failure list was lost inside the dead container, 14.12).
              set +e
              setpriv --reuid tester --regid tester --init-groups \
                env HOME=/tmp/tester-home sh -c \
                'git config --global --add safe.directory /gcw && python3 -m pytest -q --tb=short -rf ${PYTEST_ARGS:-} > /tmp/pytest-final.log 2>&1'
              RC=\$?
              tail -120 /tmp/pytest-final.log
              echo "PYTEST_RC=\$RC"
              exit \$RC
SPEC

# The pod appears seconds after the Job object; kubectl wait on a label
# selector errors out instead of waiting when nothing matches yet — poll
# first, then wait for the POD's ready condition (the JOB's own "ready"
# condition never fires on this cluster's k8s version).
POD=""
for _ in $(seq 1 60); do
  POD=$(kc get pods -l "job-name=$JOB" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)
  [ -n "$POD" ] && break
  sleep 5
done
[ -n "$POD" ] || { echo "FATAL: job pod never appeared: $JOB" >&2; exit 1; }
kc wait --for=condition=ready "pod/$POD" --timeout=300s >/dev/null

echo "== transfer: bundle + wheels into $POD =="
kc exec "$POD" -- sh -c 'rm -rf /gcw /tmp/wheels /tmp/src.bundle /tmp/pytest-final.log'
KUBECONFIG="$KC" "$KB" --context "$CTX" -n "$NS" cp "$WORK/src.bundle" "$POD:/tmp/src.bundle"
KUBECONFIG="$KC" "$KB" --context "$CTX" -n "$NS" cp "$WORK/wheels" "$POD:/tmp/wheels"

echo "== wait: the job runs the suite itself (no exec stream) =="
# No resource limits set: the pod stays BestEffort — the first eviction
# candidate, but the cluster is ours and idle at night; if an eviction
# ever eats a run, the pod phase shows it (never a fake green).
for _ in $(seq 1 120); do
  PHASE=$(kc get pod "$POD" -o jsonpath='{.status.phase}' 2>/dev/null || echo Pending)
  [ "$PHASE" = Succeeded ] || [ "$PHASE" = Failed ] && break
  sleep 10
done
PHASE=$(kc get pod "$POD" -o jsonpath='{.status.phase}' 2>/dev/null || echo Gone)
echo "== pod phase: $PHASE =="
if [ "$PHASE" = Succeeded ]; then
  RC=0
else
  RCBLOB=$(kc get pod "$POD" -o jsonpath='{.status.containerStatuses[0].state.terminated.exitCode}' 2>/dev/null || echo 1)
  RC=${RCBLOB:-1}
fi
echo "== suite tail (last 40 lines) =="
kc logs "$POD" 2>/dev/null | tail -40

if [ "$RC" -eq 0 ]; then echo "== VERDICT: GREEN (rc=0) =="; else echo "== VERDICT: RED (rc=$RC) =="; fi

if [ "$KEEP" = 1 ]; then
  echo "job kept for debugging: $JOB (ns $NS); logs: kubectl -n $NS logs $POD; full pytest log: kubectl -n $NS exec $POD -- cat /tmp/pytest-final.log"
else
  kc delete job "$JOB" --wait=false >/dev/null 2>&1
  echo "job $JOB deleted"
fi
exit "$RC"
