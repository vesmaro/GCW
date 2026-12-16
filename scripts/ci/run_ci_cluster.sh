#!/usr/bin/env bash
# run_ci_cluster.sh — run the CI shadow-leg pipeline (.ci/ci-pipeline.yml)
# on the k3s cluster (CR-033: CI on the own cluster only).
#
# SLIM VARIANT of run_test_cluster.sh (the full-suite runner): the CI job's
# steps are stdlib-only (scripts/check_catalog.py imports argparse,
# hashlib, importlib.util, json, re, sys — no pip, no wheels, no
# non-root/chmod semantics, no child-kill semantics), so this job runs
# NON-privileged. That is deliberate: it doubles as the SRE probe for the
# follow-up card d7355d76 (relaxing the privileged test job) — if a
# non-privileged job completes on this cluster, the apparmor wall is
# specific to child-process SIGKILL, not to unprivileged workloads.
#
# SYNC NOTE: the step list below mirrors .ci/ci-pipeline.yml `steps:` —
# one step today (catalog-gate). Adding a CI step means updating both.
#
# FLIP DISCIPLINE (plan_ref [ORG-v2]/S2.T2): trigger: on + blocking: true
# in the manifest happen ONLY after one green run of THIS runner (the TL
# E2E verdict — a blocking flag is unobservable while nothing invokes the
# job). Until then this file is the hand-invokable trigger mechanism.
#
# Usage: scripts/ci/run_ci_cluster.sh [--commit <sha>] [--keep]
# Requires: kubectl + KUBECONFIG (operator environment, same contract as
# run_test_cluster.sh).
set -euo pipefail

KB=${KUBECTL:-/run/host/usr/local/bin/kubectl}
KC=${KUBECONFIG:?'export KUBECONFIG=<cluster admin kubeconfig>'}
CTX=${CTX:-k3s-agents.cluster}
NS=release-pipeline      # node-cached python:3.12-slim (no ghcr pull needed)
IMAGE=${IMAGE:-python:3.12-slim}
KEEP=0
COMMIT=$(git rev-parse HEAD)

while [ $# -gt 0 ]; do
  case "$1" in
    --commit) COMMIT="$2"; shift 2 ;;
    --keep) KEEP=1; shift ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

kc() { KUBECONFIG="$KC" "$KB" --context "$CTX" -n "$NS" "$@"; }

echo "== preflight: cluster reachable =="
kc get sa default >/dev/null 2>&1 || { echo "FATAL: cluster unreachable (ctx $CTX)" >&2; exit 1; }

WORK=$(mktemp -d /tmp/gcw-cluster-ci.XXXXXX)
trap 'rm -rf "$WORK"' EXIT

echo "== source: git bundle (--all HEAD) of $COMMIT =="
git bundle create "$WORK/src.bundle" --all HEAD 2>&1 | tail -1

JOB="gcw-ci-$(git rev-parse --short "$COMMIT")-$(date +%s)"
echo "== job: $JOB (image $IMAGE, ns $NS, NON-privileged) =="
kc apply -f - >/dev/null <<SPEC
apiVersion: batch/v1
kind: Job
metadata:
  name: $JOB
  labels:
    app: gcw-ci-shadow
    gcw-commit: $(git rev-parse --short "$COMMIT")
spec:
  backoffLimit: 0
  template:
    metadata:
      labels:
        app: gcw-ci-shadow
    spec:
      restartPolicy: Never
      containers:
        - name: ci
          image: $IMAGE
          securityContext:
            privileged: false
          command:
            - sh
            - -c
            - |
              set -e
              echo "== waiting for the transfer =="
              for i in \$(seq 1 60); do
                [ -f /tmp/src.bundle ] && break
                sleep 3
              done
              [ -f /tmp/src.bundle ] || { echo "FATAL: transfer never arrived"; exit 3; }
              echo "== setup: apt + shim + clone =="
              apt-get update -qq >/dev/null
              DEBIAN_FRONTEND=noninteractive apt-get install -y -qq git make >/dev/null
              ln -sf /usr/local/bin/python3 /usr/bin/python3
              rm -rf /gcw && git clone -q /tmp/src.bundle /gcw
              cd /gcw && git checkout -q ${COMMIT}
              echo "== CI step 1: catalog-gate-shadow (make catalog-gate) =="
              set +e
              make catalog-gate > /tmp/ci-final.log 2>&1
              RC=\$?
              tail -30 /tmp/ci-final.log
              echo "CI_RC=\$RC"
              exit \$RC
SPEC

POD=""
for _ in $(seq 1 60); do
  POD=$(kc get pods -l "job-name=$JOB" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)
  [ -n "$POD" ] && break
  sleep 5
done
[ -n "$POD" ] || { echo "FATAL: job pod never appeared: $JOB" >&2; exit 1; }
kc wait --for=condition=ready "pod/$POD" --timeout=300s >/dev/null

echo "== transfer: bundle into $POD =="
kc exec "$POD" -- sh -c 'rm -rf /gcw /tmp/src.bundle /tmp/ci-final.log'
KUBECONFIG="$KC" "$KB" --context "$CTX" -n "$NS" cp "$WORK/src.bundle" "$POD:/tmp/src.bundle"

echo "== wait: the job runs the CI steps itself (no exec stream) =="
for _ in $(seq 1 60); do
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
echo "== CI log tail =="
kc logs "$POD" 2>/dev/null | tail -30

if [ "$RC" -eq 0 ]; then echo "== VERDICT: GREEN (rc=0) =="; else echo "== VERDICT: RED (rc=$RC) =="; fi

if [ "$KEEP" = 1 ]; then
  echo "job kept for debugging: $JOB (ns $NS); logs: kubectl -n $NS logs $POD"
else
  kc delete job "$JOB" --wait=false >/dev/null 2>&1
  echo "job $JOB deleted"
fi
exit "$RC"
