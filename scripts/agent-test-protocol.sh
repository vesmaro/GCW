#!/usr/bin/env bash
# agent-test-protocol.sh — mechanical verification that GCW customizations
# are installed and discoverable by VS Code Copilot Chat.
#
# This script CANNOT test agent behaviour (that requires a live chat session
# with a human or LLM judge). It verifies the MECHANICAL prerequisites:
#   - Instructions installed and valid
#   - Agents installed with canonical tool names
#   - Skills installed with name matching directory
#   - Verify passes
#   - Health-check passes
#
# For BEHAVIOURAL tests (does the agent apply context hygiene?), see
# docs/en/agent-test-protocol.md — a manual test protocol with specific
# prompts and expected signals.
#
# Usage:
#   bash scripts/agent-test-protocol.sh
#   make agent-test

set -uo pipefail   # no -e: grep returning non-zero must not abort the script

REPO_ROOT="$(cd "$(dirname "${0}")/.." && pwd)"
COPILOT_DIR="${HOME}/.copilot"
PASS=0
FAIL=0
WARN=0

green() { printf "\033[32m%s\033[0m\n" "$1"; }
red()   { printf "\033[31m%s\033[0m\n" "$1"; }
yellow(){ printf "\033[33m%s\033[0m\n" "$1"; }
bold()  { printf "\033[1m%s\033[0m\n" "$1"; }

check() {
    local label="$1"
    local condition="$2"
    local detail="${3:-}"
    if eval "$condition" >/dev/null 2>&1; then
        green "  ✅ $label"
        PASS=$((PASS + 1))
    else
        red "  ❌ $label"
        [ -n "$detail" ] && echo "     $detail"
        FAIL=$((FAIL + 1))
    fi
}

warn() {
    local label="$1"
    local detail="${2:-}"
    yellow "  ⚠  $label"
    [ -n "$detail" ] && echo "     $detail"
    WARN=$((WARN + 1))
}

echo ""
bold "═══════════════════════════════════════════════════════════════"
bold "  GCW Agent Test Protocol — Mechanical Verification"
bold "═══════════════════════════════════════════════════════════════"
echo ""

# ── 1. Instructions ──────────────────────────────────────────────
bold "1. Instructions (always-loaded context rules)"
echo ""

REQUIRED_INSTRUCTIONS=(
    "architectural-committee.instructions.md"
    "communication-language.instructions.md"
    "context-hygiene.instructions.md"
    "context-safety.instructions.md"
    "destructive-actions.instructions.md"
    "docs-sync-runtime.instructions.md"
    "gcw-agent-behavior.instructions.md"
    "git-workflow.instructions.md"
    "lint-and-validate.instructions.md"
    "response-style.instructions.md"
    "scope-discipline.instructions.md"
    "sensitive-data.instructions.md"
    "token-economics.instructions.md"
)

for instr in "${REQUIRED_INSTRUCTIONS[@]}"; do
    check "Instruction '$instr' installed" \
        "[ -f '${COPILOT_DIR}/instructions/${instr}' ]" \
        "Missing: ~/.copilot/instructions/${instr}"
done

# Check applyTo: '**' in key instructions
for instr in context-hygiene gcw-agent-behavior; do
    check "Instruction '${instr}' has applyTo: '**'" \
        "grep -q \"applyTo: '\\*\\*'\" '${COPILOT_DIR}/instructions/${instr}.instructions.md'" \
        "applyTo field missing or wrong — instruction won't load for all agents"
done

echo ""

# ── 2. Agents ────────────────────────────────────────────────────
bold "2. Agents (canonical tool names + key agents present)"
echo ""

KEY_AGENTS=(
    "tech-lead"
    "senior-system-engineer"
    "senior-frontend-developer"
    "senior-dba"
    "senior-qa-engineer"
    "sre-devops"
    "senior-security-engineer"
    "code-reviewer"
    "troubleshooter"
    "researcher"
    "executor"
    "concierge"
    "agent-architect"
    "product-architect"
    "analytics-lead"
    "data-analyst"
    "docs-writer"
    "tech-writer"
    "model-manager"
    "session-operator"
)

for agent in "${KEY_AGENTS[@]}"; do
    check "Agent '${agent}' installed" \
        "[ -f '${COPILOT_DIR}/agents/${agent}.agent.md' ]" \
        "Missing: ~/.copilot/agents/${agent}.agent.md"
done

# Check for deprecated tool names in ALL installed agents
DEPRECATED_FOUND=0
for f in "${COPILOT_DIR}"/agents/*.agent.md; do
    name=$(basename "$f" .agent.md)
    tools_line=$(grep "^tools:" "$f" 2>/dev/null | head -1)
    if echo "$tools_line" | grep -qE "'(file|todo|fetch|terminal)'"; then
        red "  ❌ Agent '$name' has deprecated tool names: $tools_line"
        DEPRECATED_FOUND=$((DEPRECATED_FOUND + 1))
        FAIL=$((FAIL + 1))
    fi
done
if [ "$DEPRECATED_FOUND" -eq 0 ]; then
    green "  ✅ No deprecated tool names in any agent"
    PASS=$((PASS + 1))
fi

# Check tech-lead has execute (orchestrator — ADR 0024: TL is a department
# lead with an escape hatch; the pre-0024 'orchestrator-verify, no edit'
# state was superseded by the ratified escape-hatch doctrine)
check "Tech Lead has 'execute' tool (orchestrator, ADR 0024)" \
    "grep '^tools:' '${COPILOT_DIR}/agents/tech-lead.agent.md' | grep -q \"'execute'\"" \
    "Tech Lead cannot run verify/test — check tool_profile"

# Check tech-lead has the agent tool (department lead dispatches specialists)
check "Tech Lead has 'agent' tool (orchestrator)" \
    "grep '^tools:' '${COPILOT_DIR}/agents/tech-lead.agent.md' | grep -q \"'agent'\"" \
    "Tech Lead cannot dispatch — check tool_profile"

echo ""

# ── 3. Skills ────────────────────────────────────────────────────
bold "3. Skills (name matches directory, key skills present)"
echo ""

KEY_SKILLS=(
    "gcw-senior-charter"
    "gcw-scope-discipline"
    "gcw-team-directory"
    "gcw-tool-profiles"
    "clarifying-questions"
    "feedback-report"
    "task-breakdown"
    "task-assignment"
    "task-tracking"
    "model-routing"
    "clean-architecture-rules"
    "follow-instructions"
)

for skill in "${KEY_SKILLS[@]}"; do
    check "Skill '${skill}' installed" \
        "[ -f '${COPILOT_DIR}/skills/${skill}/SKILL.md' ]" \
        "Missing: ~/.copilot/skills/${skill}/SKILL.md"
done

# Check skill name matches directory (VS Code requirement)
NAME_MISMATCH=0
for d in "${COPILOT_DIR}"/skills/*/; do
    dirname=$(basename "$d")
    skillname=$(grep "^name:" "${d}SKILL.md" 2>/dev/null | head -1 | sed 's/name: //; s/^"//; s/"$//')
    if [ -n "$skillname" ] && [ "$dirname" != "$skillname" ]; then
        red "  ❌ Skill name mismatch: dir='$dirname' name='$skillname'"
        NAME_MISMATCH=$((NAME_MISMATCH + 1))
        FAIL=$((FAIL + 1))
    fi
done
if [ "$NAME_MISMATCH" -eq 0 ]; then
    green "  ✅ All skill names match directory names"
    PASS=$((PASS + 1))
fi

echo ""

# ── 4. Repo integrity ────────────────────────────────────────────
bold "4. Repo integrity (verify + health-check)"
echo ""

cd "$REPO_ROOT"

if python3 scripts/manage_customizations.py verify >/dev/null 2>&1; then
    green "  ✅ make verify passes"
    PASS=$((PASS + 1))
else
    red "  ❌ make verify fails — run 'make verify' for details"
    FAIL=$((FAIL + 1))
fi

if python3 scripts/manage_customizations.py health-check >/dev/null 2>&1; then
    green "  ✅ make health-check passes"
    PASS=$((PASS + 1))
else
    red "  ❌ make health-check fails — run 'make health-check' for details"
    FAIL=$((FAIL + 1))
fi

echo ""

# ── 5. Summary ───────────────────────────────────────────────────
bold "═══════════════════════════════════════════════════════════════"
printf "  Passed: %s  |  Failed: %s  |  Warnings: %s\n" \
    "$(green $PASS)" "$(red $FAIL)" "$(yellow $WARN)"
bold "═══════════════════════════════════════════════════════════════"
echo ""

if [ "$FAIL" -gt 0 ]; then
    red "❌ MECHANICAL CHECK FAILED — fix errors above before behavioural testing."
    echo ""
    echo "Common fixes:"
    echo "  make install-all          # reinstall all agents/skills/instructions"
    echo "  make verify               # check repo integrity"
    echo "  make health-check         # check installed agents for canonical tool names"
    echo ""
    echo "Then reload VS Code: Ctrl+Shift+P → Developer: Reload Window"
    exit 1
fi

green "✅ MECHANICAL CHECK PASSED — all customizations installed and valid."
echo ""
echo "Next: run BEHAVIOURAL tests (manual) — see docs/en/agent-test-protocol.md"
echo "  Test 1: Goal Drift      — give Tech Lead a task, check for '**Goal:**' prefix"
echo "  Test 2: Context Rot     — ask about a big file, check agent uses search not full read"
echo "  Test 3: Context Pollution — delegate a task, check result is summarised not raw"
echo "  Test 4: Credit Assignment — check for '**Trace:**' in output contract"
echo ""
exit 0