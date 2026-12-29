#!/usr/bin/env bash
# run_mirror_cluster.sh — operator entry for the CR-090 mirror-release leg
# (.ci/mirror-pipeline.yml is the declarative contract; CR-033: own cluster).
# The pod-spec itself is rendered by the SINGLE executable generator —
# `mirror_reconcile.py --print-manifest` — so the runner and the CronJob poller
# can never drift apart (cascade F-6). The CronJob entrance creates the same
# deterministic job name — the executor-wide lock (K3).
#
# DRY-REGISTRATION (ci-pipeline precedent): the poller CronJob stays unapplied
# until one green run of THIS runner + the TL E2E verdict. This script is the
# hand-invokable trigger mechanism until then.
#
# Usage: scripts/ci/run_mirror_cluster.sh --tag vX.Y.Z
#            [--ref <private-oid>] (--chain-prev <pub-tag> | --no-chain) [--keep]
# Requires: kubectl + KUBECONFIG; cluster secrets gcw-mirror-read-token,
#           gcw-mirror-write-token, gcw-mirror-hub-token (SRE phase; key: token).
set -euo pipefail

KB=${KUBECTL:-/run/host/usr/local/bin/kubectl}
KC=${KUBECONFIG:-}
CTX=${CTX:-k3s-agents.cluster}
NS=gcw-ci-test
TAG=""; REF=""; CHAIN=""; NOCHAIN=0; KEEP=0; MODE=""; COMMIT_ARG=""

while [ $# -gt 0 ]; do
  case "$1" in
    --plan) MODE="plan"; shift ;;
    --commit) COMMIT_ARG="${2:-}"; shift 2 ;;
    --tag) TAG="${2:-}"; shift 2 ;;
    --ref) REF="${2:-}"; shift 2 ;;
    --chain-prev) CHAIN="${2:-}"; shift 2 ;;
    --no-chain) NOCHAIN=1; shift ;;
    --keep) KEEP=1; shift ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done
if [ "$MODE" != "plan" ] && [ -z "$TAG" ]; then
  echo "usage: --tag vX.Y.Z [--ref sha] (--chain-prev T | --no-chain)  |  --plan [--commit sha]" >&2
  exit 2
fi
# shape validation on quoted values (wave-3 Q2 defense in depth) — argument
# errors are reported BEFORE the environment requirement
if [ -n "$TAG" ] && ! printf '%s' "$TAG" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$'; then
  echo "FATAL: --tag must be vX.Y.Z" >&2; exit 2
fi
if [ -n "$CHAIN" ] && ! printf '%s' "$CHAIN" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$'; then
  echo "FATAL: --chain-prev must be vX.Y.Z" >&2; exit 2
fi
if [ -n "$REF" ] && ! printf '%s' "$REF" | grep -Eq '^[0-9a-fA-F]{7,40}$'; then
  echo "FATAL: --ref must be a hex commit-ish" >&2; exit 2
fi
[ -n "$KC" ] || { echo "FATAL: export KUBECONFIG=<cluster admin kubeconfig>" >&2; exit 2; }
if [ -n "$CHAIN" ] && [ "$NOCHAIN" = 1 ]; then echo "--chain-prev and --no-chain are exclusive" >&2; exit 2; fi
if [ -z "$CHAIN" ] && [ "$NOCHAIN" = 0 ]; then
  echo "chain is a required choice (archcom K8): --chain-prev <previous public tag> or --no-chain" >&2
  exit 2
fi
# the generator validates the tag shape too (single source); --ref stays a runner
# note (the job pins the tag; ref equality is re-checked inside the pod)
[ -z "$REF" ] || echo "note: --ref $REF (the leg re-verifies it against the tag peel)"

kc() { KUBECONFIG="$KC" "$KB" --context "$CTX" -n "$NS" "$@"; }

echo "== preflight: cluster reachable, secrets present =="
kc get sa default >/dev/null 2>&1 || { echo "FATAL: cluster unreachable (ctx $CTX)" >&2; exit 1; }
if [ "${MODE:-}" = "plan" ]; then SECS="read"; else SECS="read write hub"; fi
for sec in $SECS; do
  kc get secret "gcw-mirror-${sec}-token" >/dev/null 2>&1 \
    || { echo "FATAL: secret gcw-mirror-${sec}-token missing (SRE phase)"; exit 1; }
done

if [ "${MODE:-}" = "plan" ]; then
  # GWS diagnosis via L1 (2026-12-29): the full mirror gate (c) runs BEFORE the
  # release cut — tag+object publish only onto a tree whose snapshot self-
  # sufficiency is green ON THE CLUSTER in the clean single-branch clone shape.
  # Publishes nothing (public_mirror.py plan writes nothing); a red plan blocks
  # the cut — «tag published on an unrealistically-green tree» becomes
  # unreachable by procedure. Usage:  --plan [--commit <candidate-sha>]
  COMMIT="${COMMIT_ARG:-$(git rev-parse origin/main 2>/dev/null || git rev-parse HEAD)}"
  COMMIT=$(git rev-parse --verify "${COMMIT}^{commit}" 2>/dev/null) \
    || { echo "FATAL: --commit resolves to no commit" >&2; exit 2; }
  case "$COMMIT" in
    [0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]*) : ;;
    *) echo "FATAL: --commit must resolve to a full 40-hex sha" >&2; exit 2 ;;
  esac
  [ "${#COMMIT}" -eq 40 ] || { echo "FATAL: --commit must be a full sha" >&2; exit 2; }
  SHORT=$(git rev-parse --short "$COMMIT")
  PJOB="gcw-mirror-plan-${SHORT}"
  PLAN_ERR=$(mktemp)
  if ! kc apply -f - 2>"$PLAN_ERR" <<PLAN
apiVersion: batch/v1
kind: Job
metadata:
  name: $PJOB
  labels:
    app: gcw-mirror-plan
    gcw-commit: $SHORT
spec:
  backoffLimit: 1
  activeDeadlineSeconds: 5400
  ttlSecondsAfterFinished: 1209600
  template:
    metadata:
      labels:
        app: gcw-mirror-plan
    spec:
      restartPolicy: Never
      automountServiceAccountToken: false
      containers:
        - name: plan
          image: ${IMAGE:-python:3.12-slim}
          securityContext:
            privileged: true
          env:
            - name: MIRROR_REPO_PRIVATE
              value: "Korrnals/GCW"
            - name: MIRROR_REPO_PUBLIC
              value: "vesmaro/GCW"
            # Bug cc5e010e: the pod has no git config — the snapshot's commit-tree
            # died with exit 128 (auto-detect finds no email). Same identity env as
            # the delivery-job render in mirror_reconcile.py (GIT_IDENTITY_ENV):
            # the mirror bot, never a machine-guessed or personal identity (CR-032).
            - name: GIT_AUTHOR_NAME
              value: "Korrnals"
            - name: GIT_AUTHOR_EMAIL
              value: "Korrnals@users.noreply.github.com"
            - name: GIT_COMMITTER_NAME
              value: "Korrnals"
            - name: GIT_COMMITTER_EMAIL
              value: "Korrnals@users.noreply.github.com"
          command:
            - sh
            - -c
            - |
              set -e
              apt-get update -qq >/dev/null 2>&1
              DEBIAN_FRONTEND=noninteractive apt-get install -y -qq git make >/dev/null
              ln -sf /usr/local/bin/python3 /usr/bin/python3 || true
              export GCW_RELEASE_TOKEN=\$(cat /run/secrets/read/token)
              printf '#!/bin/sh\ncase "\$1" in\n *[Uu]sername*) printf Korrnals\\n;;\n *[Pp]assword*) cat /run/secrets/read/token;;\n *) exit 1;;\nesac\n' > /tmp/askpass.sh
              chmod 700 /tmp/askpass.sh
              export GIT_ASKPASS=/tmp/askpass.sh GIT_TERMINAL_PROMPT=0 LC_ALL=C LANG=C
              git clone -q "https://github.com/${MIRROR_REPO_PRIVATE:-Korrnals/GCW}.git" /gcw
              cd /gcw
              git remote add public "https://github.com/${MIRROR_REPO_PUBLIC:-vesmaro/GCW}.git"
              git fetch -q --no-tags public +refs/heads/main:refs/heads/public/main || true
              python3 scripts/public_mirror.py plan --ref $COMMIT
          volumeMounts:
            - name: read-token
              mountPath: /run/secrets/read
              readOnly: true
      volumes:
        - name: read-token
          secret:
            secretName: gcw-mirror-read-token
            defaultMode: 0400
PLAN
  then
    if grep -qi "already exists" "$PLAN_ERR"; then
      echo "note: plan job $PJOB exists; following its outcome" >&2
    else
      echo "FATAL: plan apply failed:" >&2; cat "$PLAN_ERR" >&2; rm -f "$PLAN_ERR"; exit 1
    fi
  fi
  rm -f "$PLAN_ERR"
  POD=""
  for _ in $(seq 1 60); do
    POD=$(kc get pods -l "job-name=$PJOB" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)
    [ -n "$POD" ] && break
    sleep 5
  done
  [ -n "$POD" ] || { echo "FATAL: plan pod never appeared" >&2; exit 1; }
  RESULT=Timeout
  for _ in $(seq 1 150); do
    PHASE=$(kc get pod "$POD" -o jsonpath='{.status.phase}' 2>/dev/null || echo Pending)
    [ "$PHASE" = Succeeded ] && { RESULT=Pass; break; }
    [ "$PHASE" = Failed ] && { RESULT=Fail; break; }
    sleep 40
  done
  kc logs "$POD" 2>/dev/null | grep -E "^gate|^VERDICT" | tail -6 || true
  if [ "$RESULT" = Pass ]; then
    echo "== PRE-CUT PLAN: GREEN — gate (c) green in the clean single-branch clone; the release cut may proceed =="
    kc delete job "$PJOB" --wait=false >/dev/null 2>&1
  else
    echo "== PRE-CUT PLAN: RED — DO NOT CUT on this tree (fix content first, rerun the plan) =="
    echo "job $PJOB kept for triage"
  fi
  [ "$RESULT" = Pass ]
  exit $?
fi
JOB="gcw-mirror-${TAG}"
CHAIN_ARGS=(--chain-prev "$CHAIN")
[ "$NOCHAIN" = 1 ] && CHAIN_ARGS=(--chain-prev "")

echo "== job: $JOB rendered by the generator (two-phase, ns $NS) =="
APPLY_ERR=$(mktemp)
if ! python3 "$(dirname "$0")/mirror_reconcile.py" --print-manifest --tag "$TAG" \
      "${CHAIN_ARGS[@]}" | kc apply -f - 2>"$APPLY_ERR"; then
  if grep -qi "already exists" "$APPLY_ERR"; then
    echo "REFUSED: job $JOB already exists (executor-wide lock)." >&2
    echo "Succeeded runs: $(kc get job "$JOB" -o jsonpath='{.status.succeeded}' 2>/dev/null || echo none); failed: $(kc get job "$JOB" -o jsonpath='{.status.failed}' 2>/dev/null || echo none)" >&2
    rm -f "$APPLY_ERR"; exit 2
  fi
  echo "FATAL: job apply failed:" >&2; cat "$APPLY_ERR" >&2; rm -f "$APPLY_ERR"; exit 1
fi
rm -f "$APPLY_ERR"

POD=""
for _ in $(seq 1 60); do
  POD=$(kc get pods -l "job-name=$JOB" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)
  [ -n "$POD" ] && break
  sleep 5
done
[ -n "$POD" ] || { echo "FATAL: job pod never appeared: $JOB" >&2; exit 1; }

# the wait window must exceed the job's activeDeadlineSeconds (5400): 150x40s
# ≈ 6000s, so a deadline kill is observed as Failed, never raced as Timeout
echo "== wait: build (full suite on the snapshot) then publish =="
RESULT=Timeout
for _ in $(seq 1 150); do
  PHASE=$(kc get pod "$POD" -o jsonpath='{.status.phase}' 2>/dev/null || echo Pending)
  if [ "$PHASE" = Succeeded ]; then RESULT=Pass; break; fi
  if [ "$PHASE" = Failed ]; then RESULT=Fail; break; fi
  sleep 40
done

echo "== pod phase: $RESULT =="
TAIL=$(kc logs "$POD" --all-containers=true --tail=40 2>/dev/null | tail -40 || echo "(no logs)")
echo "$TAIL"

# Status is written here, not in the pod (the pod holds no cluster credentials).
ERR_TAIL=$(printf '%s' "$TAIL" | grep -iE "REFUSED|FAILED|FATAL|ERROR" | tail -3 | tr '\n' ' ' | cut -c1-480)
# hub probe fields ride the same ConfigMap (drift board consumer is a follow-up
# card — until then this is the operator view, docs say "planned consumer")
HUB_VER=$(curl -sf --max-time 30 https://raw.githubusercontent.com/vesmaro/agent-plugins/HEAD/marketplace.json 2>/dev/null \
  | python3 -c 'import json,sys
d=json.load(sys.stdin)
e=next((x for x in (d.get("plugins") or d.get("entries") or []) if isinstance(x,dict) and x.get("name")=="gcw"),None)
print(e.get("version","") if e else "")' 2>/dev/null || echo "")
HUB_PROBE=unreadable; [ -n "$HUB_VER" ] && { [ "${TAG#v}" = "$HUB_VER" ] && HUB_PROBE=match || HUB_PROBE=lag; }
kc create configmap mirror-sync-status \
  --from-literal=attempted_tag="$TAG" \
  --from-literal=result="$RESULT" \
  --from-literal=error_tail="${ERR_TAIL:-}" \
  --from-literal=hub_entry_version="$HUB_VER" \
  --from-literal=hub_probe="$HUB_PROBE" \
  --from-literal=timestamp="$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --dry-run=client -o yaml | kc apply -f - >/dev/null 2>&1 || echo "WARN: status configmap write failed"

if [ "$RESULT" = Pass ]; then echo "== VERDICT: GREEN — mirror delivered $TAG (hub probe: $HUB_PROBE) =="; else
  echo "== VERDICT: RED — release stays open (CR-090); triage: kubectl -n $NS logs $POD --all-containers =="
fi

# Forensics policy (K6): PASS deletes unless --keep; FAIL and Timeout KEEP the
# job (the name lock also keeps it visible; delete only after triage — runbook).
if [ "$RESULT" = Pass ] && [ "$KEEP" != 1 ]; then
  kc delete job "$JOB" --wait=false >/dev/null 2>&1
  echo "job $JOB deleted (status remains in configmap mirror-sync-status)"
else
  echo "job $JOB kept ($RESULT; delete after triage to re-arm the lock)"
fi
[ "$RESULT" = Pass ]
