---
applyTo: '**'
description: Writing or fixing timing-sensitive tests, pinning build toolchains, changing env-injection contracts, briefing read-only auditors, repeating owner reminders, re-running flaky tests, verifying CLI flags, releasing a root module with a nested module, probing external registries, reporting access-denial verdicts, writing or reviewing state-file writers, running vesma test-ring gate suites, collecting a file's facts (importers, schemas, verbatim ask) before the first edit of that file — evidence-backed verification gates
---

> **RU:** Инженерная верификация: тайминговые ассерты — только по абсолютным планкам с запасом на порядки больше джиттера; toolchain-пин с рождения проекта; env-контракты проверяются по ВСЕМ потребителям; брифы аудиторам — без shell-команд для read-only профилей; напоминания владельцу — с датой, условием закрытия и поиском перед повторением; третий однотипный транзиент — инженерный фикс в корне, не реран; CLI-флаг проверяется реальным вызовом с этим флагом; релиз корня с nested-модулем — дифф против последнего nested-тега и lockstep-bump сумм по обеим ногам; проба внешнего реестра — 404 не значит «нет доступа», пока не проверена форма запроса (Accept: полный список манифест-типов, не wildcard); вердикт «нет доступа» — минимум два независимых подтверждения, владельческие действия на одиночном 404/403 не основываются; любой перезаписчик state-файла — temp+fsync+rename (атомарная запись); перед ПЕРВОЙ правкой файла в сессии собираются факты — кто использует файл, какие схемы затронуты, дословный заказ (fail-closed; исключения — только манифест с причинами и сроками годности; подпись пробы — строка «Facts: …» перед первым Edit/Write; 2 пропуска за цикл = пересмотр правила по CR-046). Канонизировано из релизно-каскадных циклов апстрим-репозитория 28–30.09.2026, access-denial инцидентов vesmaro 01–03.10.2026 и ратифицированного заимствования программы «Ассимиляция ECC» (архком 2026-12-05, Korrnals/GCW#120).

# Engineering Verification — evidence-backed gates from the release cycles of an upstream memory-stack repository (2026-09-28/29 and 09-29/30)

Twelve gates. Gates 1–8 were each paid for with a red release, a broken
tag, or a three-iteration debug loop in an upstream memory-stack
repository; gates 9–10 were paid for with false access-denial diagnoses
against the vesmaro org (2026-10); gate 11 was paid for with a state
store lost to a crash mid-run (2026-11). Gate 12 was NOT paid for by an
in-house incident: it is a ratified borrowing from the ECC assimilation
program (architectural committee 2026-12-05, Korrnals/GCW#120), and its
donor evidence is marked external below — the rule's own metric is
pending and will come from the P-probe. Every rule carries its evidence
inline. Go was the incident stack of gates 1–8; each rule names its
cross-stack equivalents.

## 1. Timing asserts — absolute thresholds, never bare relative comparisons

**FORBIDDEN:** near-equal relative comparisons of two live wall-clock
readings without a tolerance (`replay_remaining >= first_remaining`,
`elapsed_after <= elapsed_before`). Sub-microsecond timer jitter on
shared runners flips them: the v1.6.0 release went red on a **692 ns**
delta (upstream issue #86).

**Rule:** drive the scenario to an **absolute threshold** — budget
exhaustion or a deliberate delay — where the detection margin is
orders of magnitude above jitter, then assert against the absolute
number. Reference fix `beec5e0` (upstream): the first leg burns
80 % of the budget, the assert is `replay >= 45 ms` — a 36 ms
counterfactual margin versus nano-scale jitter. Same shape for a TS
token bucket or a Python leaky bucket: burn to the boundary, assert
the absolute remainder, never the ordering of two live readings.

- A tolerance is acceptable ONLY when it is orders of magnitude
  smaller than the semantic difference it must distinguish — a
  tolerance comparable to the regression it should catch blinds the
  test to that regression.
- **Readiness latches:** `waitFor(StateReady)` followed immediately by
  `Verify` is a race under load — readiness observed once does not
  mean the dependent effect is visible yet. Poll-retry until ready
  inside a bounded window, then assert (upstream issue #88).
- Unit tests mock time entirely (`test-automation`); this rule governs
  the tests where timing IS the behavior under test.

## 2. Build determinism — pin the toolchain at project birth

- **(a)** The toolchain directive lands with the FIRST commit, not
  after the first red gate: `toolchain` in `go.mod`, `.nvmrc` /
  `package.json` `engines`, `rust-toolchain.toml`, `.python-version`
  plus lockfile. Coverage percentages and other instrument metrics are
  functions of the toolchain version: identical code under Go 1.26.8
  (runner) vs 1.27.1 (local) changed the coverage denominator from 112
  to 132 blocks — 6 packages "below floor" on the SAME code, release
  v1.6.1 red.
- **(b)** Proving which toolchain a process ACTUALLY ran: read
  `/proc/<pid>/exe` (resolve the symlink). Do not trust `go version`-
  style self-reports alone — a re-exec'd process reports the wrong
  self-description.

## 3. Env contracts outlive their fixes — render-verify across ALL consumers

An injected env value (`values` / `pipelineEnv` / CI matrix variable /
image default) holds ONLY if nothing in the process tree overwrites it.
An upstream memory-stack repository needed THREE iterations to close one
defect:

1. bootstrap's unconditional `export` stomped the per-project pin →
2. the "respect existing value" fix exposed the image default
   (`GOTOOLCHAIN=local`) for NOT-pinned projects →
3. the root fix renders an EXPLICIT value: "project pin OR `auto`".

**Rules:**

- **(a)** When changing a workflow contract (bootstrap, templates,
  entrypoints), run a render verification across **ALL consumers** —
  counters per class (pinned / auto / default-inherited), not only the
  consumer that failed.
- **(b)** A "semantics-preserving" fix MUST enumerate whose implicit
  defaults it exposes to the light — the fix that starts respecting
  existing values is exactly the one that reveals what the previous
  stomp was hiding.
- **(c)** A point patch of one consumer on a systemic defect is a
  masked silent degradation — fix the root (render the value
  explicitly for everyone), do not special-case the reporter.

## 4. Auditor briefs match the tool profile

`gcw-senior-security-engineer` has NO execute/Bash tool. A cascade
brief addressed to it must not prescribe shell commands, worktree
operations, or `git` invocations: hand it two snapshots (base and
branch) prepared for reading, or embed the diff/context needed for
read-only verification. Evidence: the 2026-09-28 cascade — the auditor
honestly improvised by reading two adjacent checkouts; it worked, but
the audit perimeter ended up narrower than the brief implied.
Composes with `cascade-review` (the TL prepares the worktrees and
snapshots; the read-only auditor consumes them).

## 5. Owner reminders carry a close condition

Every reminder placed in a handoff, checkpoint, or «ждут владельца»
block MUST carry: **(1)** the date and source of the ask; **(2)** an
explicit **close condition**; **(3)** before repeating it next time — a
search of the neighboring memory silos for completion evidence. A
reminder without these becomes immortal: the PAT+ghcr reminder in an
upstream project repeated for 3 days AFTER completion, until the owner
corrected it on 2026-09-29. Composes with `progress-reporting` (the
block shape) and the Vesma pack memory canon (search before re-asking is
the G4 discipline applied to reminders).

## 6. Repeated transients — the third occurrence is an engineering fix, not a re-run

**FORBIDDEN:** re-running the suite until a familiar transient goes
green and recording that as a pass. One re-run with a diagnosis is
doubt; a second is a pattern.

**Rule:** by its third occurrence — across runs, waves, or sessions — a
transient loses re-run immunity: every further occurrence is answered
with a tracked engineering-fix task at the root cause, not another
re-run. A flaky test IS a broken test: it red-lights every future wave
that touches it and trains the team to read red as noise. Evidence: the
`DuplicateNodeID` flake in the upstream repository recurred three times
across the 2026-09-28/29 sessions before it stopped being re-run and
became upstream issue #91 with a fix at the root.

## 7. A CLI flag is verified only by an invocation that carries it

**Rule:** verifying a CLI flag/argument means running the real
command WITH that flag and asserting the flag's effect on output,
exit code, or behavior — both in the pre-release smoke check and in
any "verified" claim a report makes. A bare invocation without the
flag, or reading `--help`, is NOT verification of the flag: it
proves the command exists, not that the flag works. `--help` remains
the check for syntax; effect needs the real call. Evidence:
upstream, 2026-09-28 — a flag bug was "verified" by a bare
invocation without the flags and shipped as the red tag v1.6.6. Same
shape in any stack: assert the effect of `pytest -k`, `npm run --
--flag`, `docker build --flag` — never just the exit of a default
run.

## 8. Nested-module releases — diff against the nested tag, bump sums on both legs

For a repo where a root module consumes a nested module (Go
workspaces, monorepo sub-modules):

- **(a) Tag-drift check.** Releasing the ROOT module REQUIRES
  `git diff <last-nested-tag> main -- <nested>/` as a release-
  checklist item. The current wave's own diff is not enough — it
  cannot see the drift other waves have accumulated in the nested
  module since its last tag. Evidence: upstream, 2026-09-30 — 68
  lines of the nested module shipped inside v1.6.x with no nested
  tag; found only by diffing the v0.4.0 tag against main, because
  every wave reviewed only its own diff.
- **(b) Lockstep bumps carry their sums.** Bumping a nested-module
  `require` always updates `go.mod` AND `go.sum` (plus `go.work.sum`
  where present) on both legs — the nested module and the consumer.
  The release check for an external consumer MUST build in MODULE
  mode, where `go.sum` is actually enforced; workspace mode silently
  supplies the missing sum and masks the break. Evidence: upstream
  `ee147ab` bumped `require v0.5.0` without the `go.sum` entry —
  tag v1.7.0 did not build for external consumers in module mode.

## 9. Registry probes — a 404 is not an access verdict until the request shape is verified

**Rule:** a hand-rolled probe against an OCI/Docker registry (ghcr.io,
Docker Hub, a private registry) that answers `404 Not Found` on a
manifest has NOT proven missing access until the `Accept` header is
verified against the full manifest-type list. Registries content-
negotiate the manifest representation: a request whose `Accept` does
not cover the type the artifact was pushed with is answered with the
same 404 an unknown tag gets — and the wildcard `*/*` is rejected
outright. `kubelet`, `docker`, and `podman` always send the full list,
so this failure class exists ONLY in hand-rolled `curl` probes and
homemade scripts, never in real consumers.

Working ghcr.io probe (mint the token via basic auth, use it as
Bearer; substitute `USER`, `OWNER/REPO`, `TAG`; read the token file
from `~/.secrets/`, never inline the value):

```bash
TOK=$(curl -s -u "USER:$(cat ~/.secrets/<registry-token-file>)" \
  "https://ghcr.io/token?service=ghcr.io&scope=repository:OWNER/REPO:pull" \
  | jq -r .token)
curl -s -H "Authorization: Bearer $TOK" \
  -H "Accept: application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json,application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json" \
  "https://ghcr.io/v2/OWNER/REPO/manifests/TAG"
```

Response semantics:

- `401` on an anonymous request = the package is private — a normal
  state, not a defect to fix.
- `404` after a valid token = NO access OR a wrong `Accept` header —
  the status line does not distinguish the two; re-probe with the full
  Accept list before concluding either way.

Evidence: 2026-10-03, vesmaro org — probes against a package with full
granted access (org owner; classic PAT with `repo`, `write:packages`,
`delete:packages`) returned 404. Two false diagnoses followed ("the
PAT lacks access", "the package needs an ACL entry" — the second
pushed the owner toward an irreversible-class collaborator change)
before the Accept root cause surfaced. With the full Accept list the
same probe returned 200 on the first attempt; the cluster pull secret
had been valid all along. Memory precedent: `ef381229`.

## 10. Access-denial verdicts — two independent confirmations before any owner-facing action

**FORBIDDEN:** reporting "no access" to an external service,
repository, or registry — or asking the owner for access-granting or
credential-rotation actions — on the strength of a single 404/403.

**Rule:** before an access-denial verdict leaves the session:

- **(a) Search before diagnosing.** A 404-ghost is multi-cause: auth
  header scheme, content negotiation, package ACL, visibility, wrong
  plane. Run the G4 memory search for the canonical probe method of
  THAT service first — the answer may already be paid for.
- **(b) Test the plane the consumer uses.** Metadata-plane access
  (API: git, REST, GraphQL) and data-plane access (registry manifests,
  cluster pulls) are separate grants; success on one proves nothing
  about the other.
- **(c) One probe is not a diagnosis.** A denial verdict requires at
  least two independent confirmations: a second auth scheme
  (`Authorization: token X` vs `Authorization: Bearer`), a second
  endpoint, or a known-good comparison probe against a resource you
  can read.
- **(d) Owner actions wait.** Granting access, adding collaborators,
  rotating credentials are owner actions — some irreversible-class —
  and are requested only after (a)–(c) close, never on the raw first
  404/403.

Evidence, the same week of 2026-10, both planes: the GitHub API to org
`vesmaro/*` answers the `gh` client with a 404-ghost although access
is present — the client sends `Authorization: token X` and GraphQL,
which a fine-grained PAT answers with 404 on every route; the working
scheme is `curl`/REST with `Authorization: Bearer <PAT>` (memory
precedent `e08c7fec`). Days later the ghcr Accept case (gate 9,
`ef381229`) produced two false denial diagnoses in a row. Combined
cost: evenings of misdirected work and wasted owner actions — both
preventable by questioning the probe before questioning the access.

## 11. State-file writers are atomic — temp + fsync + rename

**Rule:** every writer that overwrites a state file (a task store, a
checkpoint, a registry snapshot, any «current state» artifact) writes
to a temp file, **fsyncs it, then renames over the target** — never an
in-place rewrite, never a truncated-then-filled open. A crash mid-write
then leaves either the old complete file or the new complete file,
never a half-written one. This is domain-general canon — task stores,
memory stores, installers, generated-mirror writers, any language
(`os.replace` + `fsync` in Python, `write-to-temp + rename` in Go/TS/Shell
where the filesystem allows an atomic rename).

**Verification:**

- **Crash-injection is an M-probe** for in-repo tools: a mechanical
  scripted check (kill the writer mid-write, assert the target is
  either the old or the new complete content) joins the repo's test
  suite.
- For **external products** the probe is P-class: at acceptance, the
  product declares and demonstrates **atomic writers only** — no
  crash-injection harness is built for code the team does not own;
  «принимаем только атомарные writer'ы».

Evidence: a state store was lost after a closing-agent crash mid-run
(2026-11) and had to be rebuilt by hand from reports; the writer's
in-place rewrite was the root cause. Composes with `user-panel-methodology`
(the stand contract: rebuild the stand BEFORE further tapes after an
incident — the same half-written-state class).

## 12. Facts before the first edit — no edit without the file's facts

**Rule:** before the FIRST edit of a given file in a session, the agent
gathers and presents a fact block for THAT file — in the transcript,
BEFORE the first `Edit`/`Write` tool call on it:

- **(a) importers/users.** Who reads or references the file: grep the
  repo for the filename and its identifiers; check carrier→hub pairing
  and generator surfaces. Never infer this from the filename alone.
- **(b) schemas/formats touched.** The contracts the edit interacts
  with: frontmatter schemas, generated-doc drift checks, install-time
  resolvers, parsers, byte-exact mirror obligations.
- **(c) the verbatim ask.** The task formulation quoted VERBATIM from
  the owner or the plan document — not paraphrased from memory.

The block is anchored by a greppable marker line — the P-probe
signature below. Repeat edits of the SAME file in the same session do
not re-trigger the gate; a file the session itself created earlier in
the same session is covered by the same clause. A NEW file triggers
its own block. Coverage is by modification path, not by tool name: the
rule covers ANY in-place change to the file's content. `Edit`/`Write`
are the canonical triggers; an in-place modification through Bash
(`sed -i`, `patch`, output redirection) demands the same `Facts:` line
BEFORE the command. The P-probe mechanically watches only
`Edit`/`Write` calls — that asymmetry is accepted, but the rule text
must be honest about its scope even where the probe is not.

**Fail-closed:** if any of (a)–(c) cannot be established, the state is
«факты не собраны» — facts not gathered — and the edit does not happen
until they are; doubt is not gathered facts. This gate does NOT
duplicate the destructive-action gate: irreversible Bash actions carry
their own stop (`destructive-actions`); this gate governs editing with
context, not danger.

**Exemption manifest.** Exceptions exist only as official list entries
below, each with a reason and an expiry — NO indefinite waivers.
Manifest edits follow the same branch+review path as this file
(CR-045-compatible). A waiver past its expiry is void; relying on a
void waiver is a gate FAIL, and voided entries surface in the slice's
review report (borrowed from the AgentShield waiver shape: expiring
soon / expired always appear in the report).

| # | Scope | Reason | Expires |
| --- | --- | --- | --- |
| W-1 | `drafts/**`, `scratch/**` | Owner notes and research drafts — no downstream consumers by definition | When the content is canonized into canon/, docs/, or an instruction — that slice pays the gate |
| W-2 | Generated docs: `docs/en/registry/**`, `docs/en/agents/**`, `docs/ru/agents/**`, `docs/en/tool-profile-agent-matrix.md` | Byte-produced by `make docs-regen`; facts are gathered at the SOURCE file, which stays gated | When a surface stops being generator-produced |
| W-3 | The hub copy in a carrier→hub pair, mirrored byte-exact in the same change as its carrier | The gate was paid at the carrier; the mirror is the same logical edit | When hub copies stop being byte-exact mirrors (topology change) |
| W-4 | Synthetic fixtures under `tests/**` consumed only by the suite run | No importers beyond the runner; no canon or schema semantics | When a fixture is referenced from docs, canon, or another product's contract |

Worktrees are NOT exempt: per CR-037 a `wt/**` worktree merges into
main, so an edit to a canon or instruction file inside a worktree pays
the gate like any first edit. A blind first edit of a canon file in a
worktree is exactly what this gate exists to stop; W-1's «paid at
canonization» clause fires only AFTER that gated edit.

**Evidence:** the donor A/B figure («+2.25 quality», AgentShield
GateGuard) is EXTERNAL and not reproduced by us — it motivates the
rule, it does not verify it. Our own metric comes from the P-probe
below.

**P-probe (compliance-ring).** The mechanical check is «first edit of
a file in the transcript without a fact-block». Probe signature, fixed
with this edit:

```text
Facts: importers=<path[,path…]|none>; schema=<name[,name…]|none>; instruction="<verbatim owner/plan formulation>"
```

The marker line must appear in the transcript before the first
Edit/Write call for the file; `none` is a legal field value only with
a one-line justification next to it. PASS = the marker precedes the
first edit with all three fields present. A fact block presented
WITHOUT the `Facts:` marker line is a SKIP and a gate FAIL, not an
approximate pass — the probe greps the marker, not the prose. Field
parsing is fixed: the value of `instruction="…"` is the text between
the FIRST `instruction="` and the LAST `"` on the line — raw double
quotes and semicolons inside a verbatim formulation are tolerated by
that rule (a multi-line formulation is flattened to one line, newlines
become spaces); every other field is a semicolon-separated list.
Systematic-skip threshold: **2 skips in one measurement cycle** =
automatic rule revision per CR-046 (cause attribution: distribution /
formulation / tooling gap / no enforcement).

**Resident script-reminder: deliberately NOT built** (archcom
2026-12-05 — without a hook bus it would be only a reminder). Revisit
via CR-046 when systematic skips appear; promoting the rule to a
separate registry entry requires recurring incidents.

## Test-ring gates (vesma ecosystem)

For vesma-ecosystem repos, the Tech Lead merge gate and the Git Workflow
Specialist pre-release gate run their suites through the test ring — not
as local ad-hoc runs: `autotests/scripts/ring.sh run <suite>`; the exit
code IS the verdict (`0` green — gate passed; `1..N` product-red —
blocker; `125` ring/stand infra failure, no verdict — ring incident,
repair and retry, never counted as a red product). Full `vesma-pytest`
≈ 48 min on the node: quick local loop during dev, the ring at the
gates. Documented expected-red seeds (vesma#483) are data, not
incidents. Suite lists per gate and the full exit-code contract — source
of truth `vesmaro/autotests/docs/agent-integration.md`.

## Conflict resolution

- Composes with `lint-and-validate` — that file governs what happens
  when a gate is red (fix, never suppress); this file governs how
  tests and builds are DESIGNED so the gate is meaningful. Gate 6
  sharpens the same line: a re-run that turns red green without a
  diagnosis is a suppressed finding.
- Composes with `cascade-review` — that file decides when a cascade
  runs and its shape; this file adds the brief-format requirement for
  read-only auditors.
- Gate 10 governs the VERDICT about external access; gate 9 is its
  registry-specific instance. Gate 10 step (a) is the G4 memory-search
  discipline applied to external-access diagnosis.
- Composes with `sensitive-data` — probe tokens are read from
  `~/.secrets/` on demand into the command; never echoed, logged, or
  committed.
- Gate 12 composes with `docs-sync-runtime` — under the carrier→hub
  topology the facts are gathered at the CARRIER file; a hub-only edit
  is drift, not an edit. Gate 12 field (c) reuses gate 5's
  verbatim-source discipline for the owner's ask.
- A stricter project-local rule wins within its domain; this file is
  the default for every project that does not declare its own.
