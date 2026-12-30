.PHONY: help list list-installed install-all uninstall-all install-skills install-agents install-instructions install-skill uninstall-skill install-agent uninstall-agent install-plugin uninstall-plugin interactive lint lint-docs audit-markdown health-check agent-test update test install-deps artifacts-dir verify-log test-log sync-check cleanup-extensions release-preflight model-manager sync-shared-skills registry docs-regen docs-check probe-grants install-zcode uninstall-zcode list-zcode verify-zcode pi-build pi-install pi-link pi-uninstall pi-list pi-verify pi-clean pi-render-check hermes-status build-vscode-plugin verify-vscode-plugin vscode-plugin-rules-probe pi-connect-project verify-gates lock-fresh diff-gate public-plan public-sync public-publish public-disable public-check cascade-gate roadmap-freshness catalog-gate mirror-release

PY  := python3
PIP := $(PY) -m pip

SKILL ?= discovery-interview
AGENT ?= feature-implementation
PLUGIN ?= gcw-docs
TARGET ?= global
WORKSPACE ?=
BACKUP ?=
DRY_RUN ?=
# Pass OVERWRITE=1 to let single installs replace an already-installed file
# (same flag as the installer's --overwrite; without it install-agent exits 2
# with "Already installed").
OVERWRITE ?=
ARTIFACTS_DIR ?= artifacts
# zcode integration (integrations/zcode/install_zcode.py): storage root of the box where
# zcode runs. Leave empty to use ~/.zcode of the invoking user.
#
# NOTE (installer-home-hardening, 2026-11-10): pass integration vars ONLY in
# command form — `make install-zcode ZCODE_HOME=dir`. A prefix/export form
# (`ZCODE_HOME=dir make ...`) never reaches the installer on this machine:
# the `make` first on PATH is a distrobox_binary shim (~/.local/bin/make)
# that re-execs /usr/bin/make inside a distrobox container, and prefix
# environment does not survive the container hop (verified: /usr/bin/make
# honors `V=x make`, the shim drops it). The Makefile forwarding below is
# therefore correct — the limitation is environmental, not a Makefile
# defect. Both deploy targets additionally FAIL FAST when $HOME is
# ambiguous (several distrobox homes carry profiles) and no explicit path
# was given — nothing is written in that case.
ZCODE_HOME ?=
# pi integration (integrations/pi/install.sh): target dir for Pi user agents+skills.
# Leave empty to use ~/.agents of the invoking user.
PI_AGENTS_DIR ?=
# pi integration: the Pi agent directory that owns the global AGENTS.md
# canon core. Leave empty to use ~/.pi/agent of the invoking user.
PI_AGENT_DIR ?=
FORCE ?=
GCW_REPO_CANONICAL ?= $(abspath $(lastword $(MAKEFILE_LIST))/..)

WORKSPACE_ARG := $(if $(WORKSPACE),--workspace-path $(WORKSPACE),)
BACKUP_ARG := $(if $(BACKUP),--backup,)
DRY_RUN_ARG := $(if $(DRY_RUN),--dry-run,)
OVERWRITE_ARG := $(if $(OVERWRITE),--overwrite,)
ZCODE_HOME_ARG := $(if $(ZCODE_HOME),--zcode-home $(ZCODE_HOME),)
ZCODE_FORCE_ARG := $(if $(FORCE),--force,)
# Engine-path mappings (L2 legacy-CLI deprecation, 2026-12-17): install-zcode
# runs the installer engine — ZCODE_HOME maps to the engine's --home, and
# ADOPT=1 passes --adopt-root for the one-time UNCLAIMED-ROOT adoption of a
# profile previously installed by the deprecated bridge (records only, files
# untouched). FORCE stays bridge-only: the engine never overwrites non-GCW-
# owned files and has no --force flag at all.
ZCODE_HOME_ENGINE_ARG := $(if $(ZCODE_HOME),--home $(ZCODE_HOME),)
ZCODE_ADOPT_ARG := $(if $(ADOPT),--adopt-root,)
PI_AGENTS_ARG := $(if $(PI_AGENTS_DIR),PI_AGENTS_DIR=$(PI_AGENTS_DIR),)
PI_AGENT_ARG := $(if $(PI_AGENT_DIR),PI_AGENT_DIR=$(PI_AGENT_DIR),)
export GCW_REPO_CANONICAL

help:
	@echo "Available targets:"
	@echo "  make list               - list available skills and agents in repo"
	@echo "  make list-installed     - list installed skills/agents in user profile"
	@echo "  make install-all        - install all skills and agents to user profile (~/.copilot)"
	@echo "  make install-skills     - install only all skills"
	@echo "  make install-agents     - install only all agents"
	@echo "  make install-instructions - install only all global instructions"
	@echo "  make uninstall-all      - remove all installed skills and agents from user profile"
	@echo "  make install-skill SKILL=name TARGET=global|workspace [WORKSPACE=/path] [DRY_RUN=1]"
	@echo "  make install-agent AGENT=name TARGET=global|workspace [WORKSPACE=/path] [DRY_RUN=1] [OVERWRITE=1]"
	@echo "  make install-plugin PLUGIN=name TARGET=global|workspace [WORKSPACE=/path] [DRY_RUN=1]"
	@echo "  make update [BACKUP=1] [DRY_RUN=1]  - sync installed files with repo (checksum compare)"
	@echo "  make interactive        - run interactive installer"
	@echo "  make lint               - quick syntax check for scripts"
	@echo "  make lint-docs          - check Markdown files for common issues"
	@echo "  make audit-markdown     - authoritative markdown audit (CRITICAL/HIGH/MEDIUM)"
	@echo "  make verify             - verify repo integrity (manifests, skills, agents, links, lock freshness, hub-copy parity, skill catalog gate, public-readiness blocklist)"
	@echo "  make roadmap-freshness  - PLN roadmap/projects freshness gate ([ORG-v2]/S1); FRESHNESS_ARGS='--since YYYY-MM-DD' binds the wave bound"
	@echo "  make catalog-gate       - skill catalog gate ([ORG-v2]/S2): canonical<->sync map, unmanaged-leg parity, docs registry, shipped-surface hygiene (also a hard step of make verify)"
	@echo "  make health-check       - check installed agents for canonical VS Code tool names"
	@echo "  make agent-test         - full mechanical test: instructions + agents + skills + verify"
	@echo "  make test               - run pytest test suite (auto-installs deps if missing)"
	@echo "  make cascade-gate       - run the four cascade test modules sequentially (CR-054/CR-056-era cascade-modules runner; not a VG gate, not wired into verify/test)"
	@echo "  make probe-grants [OBSERVED=file] [PROFILE=|ROLE=] [HARNESS=stamp] [OUT=card.md] - CR-092 runtime grants probe: without OBSERVED prints the live L3 enumeration sonde; with it compares declared⊆realized and renders the probe card (once per wave start and per harness bump)"
	@echo "  make verify-log         - run verify and save log to artifacts/verify.txt"
	@echo "  make test-log           - run tests and save log to artifacts/test.txt"
	@echo "  make install-deps       - install dev dependencies (pytest, jsonschema)"
	@echo "  make sync-check         - check if installed customizations match repo"
	@echo "  make compliance-ring [PROBES=R-02,R-03] - run the canon compliance probe ring (live agents; diagnostics per ADR-0030; sandbox/transcripts under $(RING_BASE))"
	@echo "  make cleanup-extensions - remove duplicate VS Code extensions"
	@echo "  make release-preflight [VERSION=vX.Y.Z] [TESTS_TIMEOUT=SECONDS] - release-train pre-flight gate (ADR 0026): exit 0 free / 2 open train / 3 version taken / 4 freshness gate red (lint-docs or pi-mirror) / 5 full test suite red (CR-016 battery, single home: preflight)"
	@echo "  make model-manager      - launch interactive GCW model catalog manager"
	@echo "  make registry           - generate docs/en/registry/{agents,skills,instructions}.md"
	@echo "Integrations (each lives under integrations/<name>/):"
	@echo "  make install-zcode ZCODE_HOME=dir [DRY_RUN=1] [ADOPT=1] - deploy GCW into a zcode profile (installer engine; command form only, see Makefile note)"
	@echo "  make uninstall-zcode ZCODE_HOME=dir - [deprecated bridge] remove GCW-owned files from zcode (cleanup-only)"
	@echo "  make list-zcode [ZCODE_HOME=dir]      - [deprecated bridge] list GCW-owned files in zcode"
	@echo "  make verify-zcode [ZCODE_HOME=dir]     - [deprecated bridge] check deployed zcode files vs repo"
	@echo "  make pi-build                         - regenerate Pi bridge (integrations/pi/agents, skills) from GCW plugins"
	@echo "  make pi-install PI_AGENTS_DIR=dir [PI_AGENT_DIR=dir] - install GCW agents+skills into Pi + canon core (command form only)"
	@echo "  make pi-connect-project PROJECT=path  - connect a project to GCW (writes <project>/AGENTS.md bridge)"
	@echo "  make pi-link   PI_AGENTS_DIR=dir [PI_AGENT_DIR=dir]    - install as symlinks (live edits in repo propagate to Pi)"
	@echo "  make pi-uninstall PI_AGENTS_DIR=dir [PI_AGENT_DIR=dir] - remove only what the Pi bridge installed"
	@echo "  make pi-list   [PI_AGENTS_DIR=dir] - show what the bridge installed + cross-check vs ~/.agents"
	@echo "  make pi-verify                        - check integrations/pi/agents+skills in sync with GCW sources (drift)"
	@echo "  make pi-clean                         - remove generated integrations/pi/agents and /skills"
	@echo "  make pi-render-check                  - [Ф3] pi render parity: fresh bridge vs engine (byte-exact)"
	@echo "  make hermes-status                    - hermes integration status (PROPOSED, not implemented)"
	@echo "  make build-vscode-plugin              - build the VS Code marketplace plugin dist (integrations/vscode-plugin/dist, gitignored)"
	@echo "  make verify-vscode-plugin             - freshness (--check) + structure validation of the built dist"
	@echo "  make vscode-plugin-rules-probe        - build the LOCAL plugin-rules probe marketplace (dist-probe, gitignored; never published)"
	@echo "Hub Ф2 CI gates (STANDALONE — wiring into the CI pipeline is a separate ratification decision, CR-033):"
	@echo "  make verify-gates [ALLOW_PENDING=1] - [Ф2] verify gates VG-01..VG-14 over the repo (standalone; not part of make verify)"
	@echo "  make lock-fresh [ALLOW_PENDING=1]   - [Ф2] gcw.lock freshness check (VG-14; standalone)"
	@echo "  make diff-gate [SEED=kind:id|plugin:name|all] [PROFILE=copilot|zcode|pi] [DIFF_OUT=/tmp/path] - [Ф2] render 'what will actually install' deployment plan (standalone; output to stdout / DIFF_OUT, never committed)"
	@echo "Public mirror (ADR 0037, docs/en/public-mirror.md — the private repository stays private):"
	@echo "  make public-plan [REF=ref] [FAST=1] - dry run: what would be published + every gate; writes nothing"
	@echo "  make public-sync [REF=ref] [TAG=vX.Y.Z] - gates + snapshot commit on refs/heads/public/main; never pushes"
	@echo "  make public-publish [REF=ref] [TAG=vX.Y.Z] - sync + push to the remote, fast-forward only (the one command that leaves the machine); push auth: credential helper, or GCW_PUBLIC_PUSH_TOKEN_FILE=<token-file> via GIT_ASKPASS (docs/en/public-mirror.md)"
	@echo "  make public-disable - mirror off: remove the remote and the local public/main branch"
	@echo "  make public-check - cheap: every top-level entry is classified in public-surface.txt"
	@echo "  make mirror-release TAG=vX.Y.Z [REF=sha] [CHAIN_PREV=pub-tag|NO_CHAIN=1] - CR-090 mirror leg on the own cluster (docs/en/public-mirror.md §Automatic delivery; requires kubectl+KUBECONFIG and the SRE-created mirror secrets)"

list:
	python3 scripts/manage_customizations.py list

list-installed:
	python3 scripts/manage_customizations.py list-installed

install-all:
	python3 scripts/manage_customizations.py install-all $(DRY_RUN_ARG)

install-skills:
	python3 scripts/manage_customizations.py install-skills --target $(TARGET) $(WORKSPACE_ARG) $(DRY_RUN_ARG)

install-agents:
	python3 scripts/manage_customizations.py install-agents --target $(TARGET) $(WORKSPACE_ARG) $(DRY_RUN_ARG)

install-instructions:
	python3 scripts/manage_customizations.py install-instructions --target $(TARGET) $(WORKSPACE_ARG) $(DRY_RUN_ARG)

update:
	python3 scripts/manage_customizations.py update --target $(TARGET) $(WORKSPACE_ARG) $(BACKUP_ARG) $(DRY_RUN_ARG)

uninstall-all:
	python3 scripts/manage_customizations.py uninstall-all

install-skill:
	python3 scripts/manage_customizations.py install-skill $(SKILL) --target $(TARGET) $(WORKSPACE_ARG) $(DRY_RUN_ARG)

uninstall-skill:
	python3 scripts/manage_customizations.py uninstall-skill $(SKILL) --target $(TARGET) $(WORKSPACE_ARG)

install-agent:
	python3 scripts/manage_customizations.py install-agent $(AGENT) --target $(TARGET) $(WORKSPACE_ARG) $(DRY_RUN_ARG) $(OVERWRITE_ARG)

uninstall-agent:
	python3 scripts/manage_customizations.py uninstall-agent $(AGENT) --target $(TARGET) $(WORKSPACE_ARG)

install-plugin:
	python3 scripts/manage_customizations.py install-plugin $(PLUGIN) --target $(TARGET) $(WORKSPACE_ARG) $(DRY_RUN_ARG)

# ── Integrations ─────────────────────────────────────────────────────────────
# GCW ships to multiple runtimes. Each integration lives under integrations/<name>/
# with its own installer + docs. Common command shape per integration:
# install / uninstall / list / verify (+ build/link/clean where the integration
# has a separate generate step or generated artifacts).
#
#   copilot (native/source)  make install-all / uninstall-all / list-installed / verify
#   zcode                    install: make install-zcode (engine) / cleanup (deprecated bridge): uninstall-zcode / list-zcode / verify-zcode
#   pi                       make pi-install / pi-uninstall / pi-list / pi-verify (+ pi-build/link/clean)
#   hermes                   PROPOSED (ArchCom 2026-07-19), not implemented — make hermes-status
#   vscode-plugin            make build-vscode-plugin / verify-vscode-plugin (+ vscode-plugin-rules-probe)

# ── zcode integration (installer engine + deprecated bridge) ─────────────────
# Deploys GCW into a zcode user profile: skills (verbatim), agents
# (Copilot→zcode translation), instruction canon (reference copies +
# AGENTS.md managed block), prompts (slash commands).
# L2 legacy-CLI deprecation (2026-12-17; owner word 16.12 «легаси не
# оставляем»): the canonical install path is the installer ENGINE
# (`python3 -m installer install --profile zcode all`; byte parity with the
# bridge is pinned by tests/test_hub_f1_dual_run.py). The deprecated bridge
# (integrations/zcode/install_zcode.py — warns on stderr on every run) keeps
# the cleanup-only targets: uninstall/list/verify have no engine equivalents
# yet (the engine removal flow arrives with the F2 uninstall scope; no
# removal date is promised — owner decision). The bridge's ownership
# manifest lives in <zcode-home>/gcw/manifest.json; non-GCW files are never
# overwritten by the bridge without FORCE=1 — and FORCE is refused on the
# engine target below (bridge-only flag).
# A profile installed by the BRIDGE carries no engine ownership records, so
# the first engine install into it refuses (UNCLAIMED-ROOT, fail-closed
# D-MH1 G1 gate): re-run once with ADOPT=1 (records only, files untouched).
# installer-home-hardening (2026-11-10): pass integration vars ONLY in
# command form — `make install-zcode ZCODE_HOME=dir`. A prefix/export form
# (`ZCODE_HOME=dir make ...`) never reaches the installer on this machine:
# the `make` first on PATH is a distrobox_binary shim (~/.local/bin/make)
# that re-execs /usr/bin/make inside a distrobox container, and prefix
# environment does not survive the container hop (verified: /usr/bin/make
# honors `V=x make`, the shim drops it). The ambiguous-HOME fail-fast still
# lives in the bridge module (refuse_ambiguous_home) — the install-zcode
# pre-guard keeps it on the engine path until the engine grows its own
# guard (TEMP glue; replace-condition: engine-side ambiguous-home guard).

install-zcode:
	@test -z "$(FORCE)" || { echo "REFUSED: FORCE=1 is a bridge-only flag — the installer engine never overwrites non-GCW-owned files (no --force exists). For a deliberate overwrite run the deprecated bridge directly: python3 integrations/zcode/install_zcode.py install-all --zcode-home <dir> --force"; exit 2; }
	@if [ -z "$(ZCODE_HOME)" ] && [ -z "$(DRY_RUN)" ]; then $(PY) -c 'import os, sys; sys.path.insert(0, "integrations/zcode"); from install_zcode import refuse_ambiguous_home, resolve_zcode_home; refuse_ambiguous_home(resolve_zcode_home(None), explicit=bool(os.environ.get("ZCODE_HOME")), writing=True, dry_run=False)'; fi
	@$(PY) -m installer install --profile zcode all $(ZCODE_HOME_ENGINE_ARG) $(ZCODE_ADOPT_ARG) $(DRY_RUN_ARG)

# Deprecated bridge targets (cleanup-only; the engine cannot uninstall/list
# deployed profiles yet — see the section note above).
uninstall-zcode:
	python3 integrations/zcode/install_zcode.py uninstall-all $(ZCODE_HOME_ARG)

list-zcode:
	python3 integrations/zcode/install_zcode.py list-installed $(ZCODE_HOME_ARG)

verify-zcode:
	python3 integrations/zcode/install_zcode.py verify $(ZCODE_HOME_ARG)

# ── Pi integration (integrations/pi/) ────────────────────────────────────────
# Deploys the GCW agent/skill set into a Pi user profile as Pi-format subagent
# agents + Pi skills so they are discoverable via `subagent({ action: "list" })`.
# The bridge is generated by integrations/pi/build-bridge.py from the canonical
# GCW plugins (no manual edits to integrations/pi/agents or integrations/pi/skills
# — regenerate). Ownership is tracked in integrations/pi/installed.json for clean uninstall.
# installer-home-hardening (2026-11-10): PI_AGENT_DIR (canon core home) is now a
# first-class Makefile variable passed through to install.sh; write targets fail
# fast on ambiguous $HOME unless PI_AGENTS_DIR (+PI_AGENT_DIR) are explicit —
# command form only (see the note at ZCODE_HOME above).

pi-build:
	@echo "🔧 Regenerating Pi bridge from GCW plugins..."
	@python3 integrations/pi/build-bridge.py
	@echo "✓ Pi bridge regenerated (integrations/pi/agents, integrations/pi/skills, integrations/pi/manifest.json)."

pi-install:
	@$(PI_AGENTS_ARG) $(PI_AGENT_ARG) bash integrations/pi/install.sh
	@echo "✓ Agents+skills installed; GCW canon core written to Pi global AGENTS.md (PI_AGENT_DIR=$${PI_AGENT_DIR:-$$HOME/.pi/agent})."

# One-step connection of an ARBITRARY project to the GCW agent system:
# writes a marker-bounded canon pointer + profile map into <project>/AGENTS.md.
pi-connect-project:
	@test -n "$(PROJECT)" || { echo "usage: make pi-connect-project PROJECT=/absolute/path/to/project"; exit 2; }
	@bash integrations/pi/install.sh --connect-project "$(PROJECT)"

pi-link:
	@$(PI_AGENTS_ARG) $(PI_AGENT_ARG) bash integrations/pi/install.sh --link

pi-uninstall:
	@$(PI_AGENTS_ARG) $(PI_AGENT_ARG) bash integrations/pi/install.sh --uninstall

pi-list:
	@$(PI_AGENTS_ARG) bash integrations/pi/install.sh --list

pi-verify:
	@echo "Checking Pi bridge drift (regenerate + compare to committed)..."
	@python3 integrations/pi/build-bridge.py >/dev/null 2>&1
	@git diff --quiet -- integrations/pi/agents integrations/pi/skills integrations/pi/manifest.json && echo "✓ integrations/pi/agents, skills, manifest.json in sync with last commit" || { echo "⚠ Pi bridge has uncommitted drift vs committed copy — run 'make pi-build' and commit"; exit 1; }
	@echo "Checking install.sh ..."
	@bash integrations/pi/install.sh --dry-run >/dev/null && echo "✓ install.sh dry-run OK"

pi-clean:
	@echo "Removing generated integrations/pi/agents and integrations/pi/skills..."
	rm -rf integrations/pi/agents integrations/pi/skills
	@echo "✓ Cleaned. Run 'make pi-build' to regenerate."

# [Ф3] pi render parity: the fresh legacy bridge render vs the engine pi
# profile render, byte-compared in temp dirs (nothing written to the tree).
# This is the post-decommit render oracle — the committed-copy drift check
# the legacy pi-verify target used to do is void now that the generated
# integrations/pi artifacts are out of git.
pi-render-check:
	@echo "🔧 Checking pi render parity (fresh bridge vs engine)..."
	@$(PY) scripts/pi_render_check.py

# ── hermes integration (PROPOSED, not implemented) ────────────────────────────
# Hermes↔VSCode cross-session integration was proposed at ArchCom 2026-07-19
# (see integrations/hermes/README.md + proposal.md). No installer exists yet.

hermes-status:
	@echo "hermes integration: PROPOSED (ArchCom 2026-07-19), NOT implemented."
	@echo "See integrations/hermes/README.md for the proposal, status, and what would need to be built."
	@echo "Reference ADR: agent-platform repo, ADR-0016 (hermes ↔ IDE integration)."

# ── vscode-plugin integration (integrations/vscode-plugin/build.sh) ──────────
# Builds a self-contained VS Code agent-plugin marketplace distribution into
# integrations/vscode-plugin/dist/ (gitignored): plugins/gcw + .github/plugin/
# marketplace index, Claude Code spec manifests. Agents are translated by the
# engine translator (model_tier→model, tool_profile→tools) and then made
# portable by the policies in the engine module installer/vscode_plugin_build.py
# (GCW-internal keys dropped, every
# `model:` pin dropped — the user picks the model in the UI; the `tools:` list
# rewritten through the GCW→VS Code tool map; delegation bodies get the VS
# Code adapter note); version tracks the latest released CHANGELOG version.
# verify = --check freshness + validate.py.

build-vscode-plugin:
	bash integrations/vscode-plugin/build.sh

verify-vscode-plugin:
	bash integrations/vscode-plugin/build.sh --check
	python3 integrations/vscode-plugin/validate.py

# Local experiment, never published: the legacy Copilot plugin format has no
# documented folder for custom instructions (Agent Plugins 1.0 has one). The
# probe builds a tiny marketplace — one harmless rule per candidate location,
# each with its own token — into integrations/vscode-plugin/dist-probe/
# (gitignored) and prints the 30-second check. Procedure and the reading of
# the answer: dist-probe/README.md.
vscode-plugin-rules-probe:
	$(PY) integrations/vscode-plugin/probe_rules.py

uninstall-plugin:
	python3 scripts/manage_customizations.py uninstall-plugin $(PLUGIN) --target $(TARGET) $(WORKSPACE_ARG)

interactive:
	python3 scripts/manage_customizations.py interactive

lint:
	python3 -m py_compile scripts/manage_customizations.py || true

lint-docs:
	@echo "Checking Markdown files..."
	python3 scripts/lint-markdown.py

audit-markdown:
	@echo "Running authoritative markdown audit..."
	@python3 scripts/audit-markdown.py

# ── Dev dependency check ─────────────────────────────────────────────────────
# If a required module is missing, auto-install from requirements-dev.txt.
# The bootstrap is venv-safe (MIRROR-GC1): a plain `pip install` first — that
# is the only form that works inside a virtualenv. `--user` is a FALLBACK for
# native/container interpreters whose plain install fails (PEP 668
# externally-managed environments), and is guarded: inside a venv a --user
# install always hard-fails ("User site-packages are not visible in this
# virtualenv"), so there it is skipped with a clear message instead. The old
# unconditional `--user` was exactly what broke `make verify` under any venv.
define pip_install_deps
$(PY) -m pip install -r requirements-dev.txt || { \
	if [ -n "$$VIRTUAL_ENV" ]; then \
		echo "  plain pip install failed inside the virtualenv $$VIRTUAL_ENV — not retrying with --user (it cannot work inside a venv); fix the venv's pip/network first" >&2; \
		exit 1; \
	fi; \
	echo "  plain pip install failed, interpreter is not a venv — retrying with --user"; \
	$(PY) -m pip install --user -r requirements-dev.txt; \
}
endef

install-deps:
	@echo "Installing dev dependencies..."
	$(pip_install_deps)
	@echo "✓ Done"

artifacts-dir:
	@mkdir -p $(ARTIFACTS_DIR)

verify:
	@$(PY) -c "import jsonschema" 2>/dev/null || { \
		echo ""; \
		echo "⚠  jsonschema not found — installing dev dependencies..."; \
		$(pip_install_deps) || exit 1; \
		echo "✓ Dependencies installed"; \
		echo ""; \
	}
	$(PY) scripts/manage_customizations.py verify
	@echo "Checking tool_profile references..."
	@$(PY) scripts/gen_profile_matrix.py --check
	@echo "Checking generated docs drift..."
	@$(PY) scripts/gen_registry.py --check
	@$(PY) scripts/gen_agent_docs.py --check
	@echo "Checking same-name skill copy parity (issue #97)..."
	@$(PY) scripts/check_skill_parity.py --quiet
	@echo "Checking catalog gate ([ORG-v2]/S2: canonical<->sync map, unmanaged-leg parity, docs registry, shipped surfaces)..."
	@$(PY) scripts/check_catalog.py
	@echo "Checking plugin manifest schema gate ([ORG-v2]/S3: type enum, includes-only-bundle, dangling deps, includes∩dependencies; [ORG-v2]/S4: department->gcw-core rule R1)..."
	@$(PY) scripts/validate_plugin_manifests.py
	@echo "Checking bundle link matrix ([ORG-v2]/S4: generated from manifests + agent bodies, never hand-maintained)..."
	@$(PY) scripts/generate_bundle_matrix.py --check
	@echo "Checking org mapping block (CR-088: org-structure.yaml duties x tool-profiles grants -> agent-org-structure managed table)..."
	@$(PY) scripts/gen_org_mapping.py --check
	@echo "Checking framework-map sections (P8: frameworks.yaml -> stack-profile framework-map.md, generated never hand-maintained)..."
	@$(PY) scripts/gen_framework_map.py --check
	@echo "Checking hub sections carrier parity (carrier -> hub drift)..."
	@$(PY) scripts/build_hub_sections.py --check
	@echo "Checking memory handoff (canon-free repo, pack atom namespace clean)..."
	@$(PY) scripts/check_memory_handoff.py
	@echo "Checking subagent memory fragment (W4: 15 roles x 9 profiles x 5 vesma tools, snapshot contract)..."
	@$(PY) scripts/check_memory_fragment.py
	@echo "Checking tool budget caps (W4 MM-review follow-up: every tool profile stays within its cap; module needs scripts/ on sys.path for config_shield imports)..."
	@PYTHONPATH=$(CURDIR)/scripts $(PY) -m scripts.tool_budget_audit check
	@echo "Checking component-lock freshness (VG-14)..."
	@$(PY) -m installer lock --check
	@echo "Checking public-readiness blocklist (wave 78401f8c)..."
	@$(PY) scripts/public_readiness_gate.py
	@echo "Checking public-surface classification (ADR 0037)..."
	@$(PY) scripts/public_mirror.py check
	@echo "Checking roadmap/projects freshness (PLN, ADR 0040; HARD since the PLN materialization wave — precedent ORG-S2 catalog-gate)..."
	$(PY) scripts/roadmap_freshness.py $(FRESHNESS_ARGS)

# Strict entry to the PLN roadmap/projects freshness gate ([ORG-v2]/S1):
# the TL runs this with --since <wave-bound> at a wave gate. Inside
# `verify` the same script runs HARD (blocking, exit 1 on FAIL) since
# the PLN materialization wave (precedent: the ORG-S2 catalog-gate flip).
roadmap-freshness:
	$(PY) scripts/roadmap_freshness.py $(FRESHNESS_ARGS)

# Skill catalog gate ([ORG-v2]/S2, archcommittee contract 2026-12-10 SS3.2):
# canonical<->sync map, unmanaged-leg parity, docs registry<->catalog and
# shipped-surface hygiene. HARD inside `verify`; this is the strict single
# run (exit 0 green / 1 FAIL / 2 usage or configuration error).
catalog-gate:
	$(PY) scripts/check_catalog.py

# Plugin manifest schema gate ([ORG-v2]/S3, archcommittee contract
# 2026-12-10 §3.2/§4 ORG-S3): every plugins/*/plugin.json against
# schemas/plugin-json.schema.json plus the cross-file rules JSON Schema
# cannot express (dangling dependencies, includes ∩ dependencies,
# self-reference). The cascade manifest (deps -> code-review + security)
# is the first live case. HARD inside `verify`; strict single run
# (exit 0 green / 1 FAIL / 2 usage or configuration error).
schema-gate:
	$(PY) scripts/validate_plugin_manifests.py

# Bundle link matrix generator ([ORG-v2]/S4, archcommittee contract
# 2026-12-10 §3.2/§4 ORG-S4): the structural/operational edge matrix from
# plugins/*/plugin.json + agents/*.agent.md into docs/en/registry/
# bundle-matrix.{json,md}. Generated, never hand-maintained (ADR 0040);
# the --check drift leg is HARD inside `verify`. Operational edges are
# advisory forever (rule R2) — the matrix never becomes hard dependencies.
bundle-matrix:
	$(PY) scripts/generate_bundle_matrix.py

health-check:
	$(PY) scripts/manage_customizations.py health-check

agent-test:
	@bash scripts/agent-test-protocol.sh

test:
	@$(PY) -c "import pytest" 2>/dev/null || { \
		echo ""; \
		echo "⚠  pytest not found — installing dev dependencies..."; \
		$(pip_install_deps) || exit 1; \
		echo "✓ Dependencies installed"; \
		echo ""; \
	}
	$(PY) -m pytest tests/ -v

# Cascade test-modules runner (CR-054/CR-056 era; TL ruling 2026-12-04,
# supersedes the step-1 withdrawal recorded in ADR 0036): the four cascade
# test modules, sequentially (pytest's own default order — no parallelism),
# exit code propagated. Standalone runner — never referenced from
# verify/test; not a VG gate.
cascade-gate:
	$(PY) -m pytest tests/test_cascade_ledger.py tests/test_cascade_runs.py tests/test_cascade_contracts.py tests/test_cascade_roles.py

# CR-092 runtime grants probe (ArchCom 2026-12-30, canon clause 5): compare
# the declared tool_profile grants against the REALIZED tool set of a live
# in-process L3 instantiation. Without OBSERVED the target prints the sonde
# brief to run in a live subagent session; with OBSERVED=<file> it compares
# and renders the probe card. Deviation beyond the CR-092 strip set exits 1.
# Once per wave start and per harness bump; the card posts to vesma (tag
# probe) and the wave gate reads its stamp. Standalone — a closed vendor
# harness cannot be CI-pinned (CR-033), this is the CR-046 cause-4 closure.
probe-grants:
	@if [ -z "$(OBSERVED)" ]; then \
		$(PY) scripts/probe_runtime_grants.py sonde; \
	else \
		$(PY) scripts/probe_runtime_grants.py check $(if $(ROLE),--role "$(ROLE)",--profile $(or $(PROFILE),orchestrator)) --observed "$(OBSERVED)" $(if $(HARNESS),--harness "$(HARNESS)",) $(if $(OUT),--out "$(OUT)",); \
	fi

verify-log: artifacts-dir
	@$(MAKE) verify 2>&1 | tee $(ARTIFACTS_DIR)/verify.txt

test-log: artifacts-dir
	@$(MAKE) test 2>&1 | tee $(ARTIFACTS_DIR)/test.txt

# ── Maintenance targets ──────────────────────────────────────────────────────

sync-check:
	@bash scripts/sync-check.sh

sync-shared-skills:
	@echo "Syncing shared skills from skills-canonical/ to all plugins..."
	python3 scripts/sync_shared_skills.py
	@echo "✓ Shared skills synced. Run 'make verify' to confirm no drift."

cleanup-extensions:
	@bash scripts/cleanup-extensions.sh

# Compliance ring (ADR-0030): fires scripted probes at live one-shot
# headless agent sessions in disposable sandboxes and prints a plain
# Russian scorecard. Diagnostics only — NOT part of verify/test
# (a full run costs ~an hour of live agent time; TL runs it separately).
# PROBES=R-02,R-03 selects a subset. Sandbox default:
# $(RING_BASE) — transcripts 0600, canary auto-redacted, 30-day TTL.
# HOST-SIDE ONLY: run as /usr/bin/make compliance-ring — a distrobox
# `make` wrapper lands the process in a distrobox box where /opt/ZCode/zcode
# does not exist. Override the CLI binary with RING_ZCODE_CLI.
RING_BASE ?= $(HOME)/.local/state/gcw/compliance-ring
compliance-ring:
	@echo "  (кольцо живёт в host-домашнем каталоге рядом с /opt/ZCode — вызывай /usr/bin/make из host-окружения; distrobox-обёртка может завести процесс в бокс)"
	/usr/bin/python3 scripts/compliance_ring/run.py --base "$(RING_BASE)" $(if $(PROBES),--probes $(PROBES),)

# Release-train pre-flight gate (ADR 0026): run BEFORE any release cut.
# Exit codes: 0 train free (prints proposed version) / 2 open train / 3 version
# taken / 4 freshness gate red / 5 full test suite red.
# VERSION=vX.Y.Z gates a specific version; without it the target prints status only.
# The full pytest battery runs INSIDE the script as the pre-cut gate (single
# home; owner directive 2026-12-30): sequential per CR-016, capped by
# TESTS_TIMEOUT seconds (default 1800 in the script). Exploratory/status runs
# may pass SKIP=1 (documented escape — a cut never does); the gate mechanics
# and flags live in scripts/release_preflight.py.
release-preflight:
	python3 scripts/release_preflight.py $(if $(VERSION),--version $(VERSION),)$(if $(TESTS_TIMEOUT),--tests-timeout $(TESTS_TIMEOUT),)$(if $(SKIP),--skip-tests,)

model-manager:
	python3 scripts/model_manager.py

# ── Registry generation ─────────────────────────────────────────────────────

registry:
	@echo "🔧 Generating project registry..."
	@python3 scripts/gen_registry.py
	@echo "✅ Registry generated at docs/en/registry/"

# ── Generated docs regeneration ─────────────────────────────────────────────
# Single command to regenerate every auto-generated doc surface in the repo.
# Run this after ANY change to agent / skill / instruction / tool-profile
# sources so docs stay in sync. `make verify` checks drift via --check.

docs-regen:
	@echo "🔧 Regenerating all auto-generated docs..."
	@python3 scripts/gen_registry.py
	@python3 scripts/gen_profile_matrix.py
	@python3 scripts/gen_agent_docs.py
	@python3 scripts/generate_bundle_matrix.py
	@echo "✅ Regenerated: registry, tool-profile-agent-matrix, per-agent docs (EN+RU), bundle link matrix."

docs-check:
	@echo "Checking generated docs drift..."
	@python3 scripts/gen_registry.py --check
	@python3 scripts/gen_profile_matrix.py --check
	@python3 scripts/gen_agent_docs.py --check

# ── Hub Ф2 CI gates (lane B, feat/hub-f2-ci) ─────────────────────────────────
# STANDALONE (Ф2): NOT wired into `make verify` / `make test` — including
# these targets in the CI pipeline is a separate ratification decision
# (own-cluster CI, CR-033). Verdict sources: `python3 -m installer.verify`
# (lane A, VG-01..08), `python3 -m installer.lock --check` (lane A, VG-14),
# wrapper gates + lane-B metrics in scripts/gcw_ci_gates.py (VG-09 parity,
# VG-10 canon pin, VG-11 legacy ratchet, VG-12 metrics А-1/А-2, VG-13
# determinism, structural sweep VG-04..08).
# Exit codes: the glue exits 0 green / 1 FAIL / 2 usage / 3 PENDING (lane A
# entry not landed yet; ALLOW_PENDING=1 downgrades pending to pass-for-now).
# GNU make wraps a failed recipe into rc=2 and prints the original code as
# `make: *** Error N` — read N for the glue-level verdict.
# diff-gate renders the deployment plan ('what will actually install') to
# stdout and optionally DIFF_OUT (default /tmp domain) — it never writes
# into the repo and its output is NOT committed.

# SEED: kind:id | plugin:<name> | all (default all).
# PROFILE: copilot | zcode | pi (target-layout section of the report).
verify-gates:
	$(PY) scripts/gcw_ci_gates.py gates $(if $(ALLOW_PENDING),--allow-pending,)

lock-fresh:
	$(PY) scripts/gcw_ci_gates.py lock-fresh $(if $(ALLOW_PENDING),--allow-pending,)

diff-gate:
	$(PY) scripts/gcw_ci_gates.py diff-gate $(if $(SEED),--seed $(SEED),) $(if $(PROFILE),--profile $(PROFILE),) $(if $(DIFF_OUT),--out $(DIFF_OUT),)

# ── Public mirror (ADR 0037) ─────────────────────────────────────────────────
# The private repository stays private; public-surface.txt decides what is
# published. public-plan writes nothing, public-sync never pushes, and
# public-publish is the only target that contacts the outside. RERENDER has
# no make variable on purpose: a forced history rewrite (leak response) is
# made with the explicit script flag — see docs/en/public-mirror.md.
# Push authentication: git's credential helper, or set GCW_PUBLIC_PUSH_TOKEN_FILE
# to a readable file holding the token — the tool answers git's credential
# prompts from that file via GIT_ASKPASS, so the secret never enters an argv
# element, a URL, or a log (CR-090 wave; docs/en/public-mirror.md).

public-plan:
	$(PY) scripts/public_mirror.py plan $(if $(REF),--ref $(REF),) $(if $(FAST),--fast,)

public-sync:
	$(PY) scripts/public_mirror.py sync $(if $(REF),--ref $(REF),) $(if $(TAG),--tag $(TAG),)

public-publish:
	$(PY) scripts/public_mirror.py sync --push $(if $(REF),--ref $(REF),) $(if $(TAG),--tag $(TAG),)

public-disable:
	$(PY) scripts/public_mirror.py disable

public-check:
	$(PY) scripts/public_mirror.py check

# CR-090 release leg (archcom 2026-12-29, ADR 0046): delivers a PUBLISHED
# private release to the public mirror — snapshot+tag, assets from the snapshot,
# public release object, named mirror verdicts — as one locked cluster job
# (gcw-mirror-<tag>; the CronJob poller uses the same lock). CHAIN_PREV names
# the previous PUBLIC tag for the digest chain; NO_CHAIN=1 is the explicit
# chain-less first cut at a documented history gap. Trigger enablement follows
# dry-registration: one green run + the TL E2E verdict (.ci/mirror-pipeline.yml).
# Input hygiene (cascade wave-3 Q2, wave-5 refinement): make-level checks only —
# $(TAG) is expanded into the recipe line BEFORE any shell runs, so validation
# must never itself quote the raw value. Quotes/$/backticks are rejected at
# parse time; the shape (vX.Y.Z / commit-ish) is validated INSIDE the runner on
# quoted "$var". KNOWN SEMANTICS: a $(...) in a command-line variable value is
# expanded by MAKE itself (an unset reference yields the empty string, so
# TAG=v1.0.0$(FOO) arrives as the harmless truncated v1.0.0 — no shell payload,
# but silent truncation, not a guard refusal); the runner's shape check plus the
# tests' env isolation (KUBECTL=/bin/false) keep even that path from touching a
# cluster. Callers who need strict literal values pass them via files, not
# make-variable syntax.
mirror-release:
ifneq (,$(findstring ',$(TAG)))
	@echo "make mirror-release: TAG must be a clean vX.Y.Z (quote rejected)" >&2; exit 2
endif
ifneq (,$(findstring ",$(TAG)))
	@echo "make mirror-release: TAG must be a clean vX.Y.Z (quote rejected)" >&2; exit 2
endif
ifneq (,$(findstring $,$(TAG)))
	@echo "make mirror-release: TAG must be a clean vX.Y.Z ($ rejected)" >&2; exit 2
endif
ifneq (,$(findstring `,$(TAG)))
	@echo "make mirror-release: TAG must be a clean vX.Y.Z (backquote rejected)" >&2; exit 2
endif
ifneq (,$(findstring ',$(REF)))
	@echo "make mirror-release: REF must be a clean commit-ish (quote rejected)" >&2; exit 2
endif
ifneq (,$(findstring ",$(REF)))
	@echo "make mirror-release: REF must be a clean commit-ish (quote rejected)" >&2; exit 2
endif
ifneq (,$(findstring $,$(REF)))
	@echo "make mirror-release: REF must be a clean commit-ish ($ rejected)" >&2; exit 2
endif
ifneq (,$(findstring `,$(REF)))
	@echo "make mirror-release: REF must be a clean commit-ish (backquote rejected)" >&2; exit 2
endif
ifneq (,$(findstring ',$(CHAIN_PREV)))
	@echo "make mirror-release: CHAIN_PREV must be a clean vX.Y.Z (quote rejected)" >&2; exit 2
endif
ifneq (,$(findstring ",$(CHAIN_PREV)))
	@echo "make mirror-release: CHAIN_PREV must be a clean vX.Y.Z (quote rejected)" >&2; exit 2
endif
ifneq (,$(findstring $,$(CHAIN_PREV)))
	@echo "make mirror-release: CHAIN_PREV must be a clean vX.Y.Z ($ rejected)" >&2; exit 2
endif
ifneq (,$(findstring `,$(CHAIN_PREV)))
	@echo "make mirror-release: CHAIN_PREV must be a clean vX.Y.Z (backquote rejected)" >&2; exit 2
endif
	@test -n "$(TAG)" || { echo "make mirror-release: TAG=vX.Y.Z is required"; exit 2; }
	@bash scripts/ci/run_mirror_cluster.sh --tag "$(TAG)" $(if $(REF),--ref "$(REF)",) $(if $(CHAIN_PREV),--chain-prev "$(CHAIN_PREV)",$(if $(NO_CHAIN),--no-chain,))

# ── Ф3: release pipeline infra (dry-registered; see .ci/release-pipeline.yml)
# [Ф3] additive convenience entries only — the job is NOT wired to triggers;
# enabling happens after the TL E2E verdict. Fixture run publishes nothing.
release-selftest:  ## [Ф3] pins + attach planner self-test (no network)
	bash scripts/release/release_job.sh --self-test

release-fixture:  ## [Ф3] fixture mini-release pipeline (scan/build/rehearsal/attach-plan)
	bash scripts/release/release_job.sh --fixture $(FIXTURE_DIR) --tag $(FIXTURE_TAG) --commit $(or $(FIXTURE_COMMIT),0000000000000000000000000000000000000000)

# FIXTURE_DIR default: /tmp/gcw-f3-fixture/payload (create it first — see scripts/release/README.md)
FIXTURE_DIR ?= /tmp/gcw-f3-fixture/payload
FIXTURE_TAG ?= v0.0.0-fixture
