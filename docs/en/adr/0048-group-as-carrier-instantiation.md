# ADR 0048: Group as an instantiable carrier (dispatch executability in the zcode-adapter runtime)

**Date:** 2026-12-30
**Status:** Proposed — to be Accepted on the merge of the canonization wave
`feat/group-delegation-executability` (branch + review per CR-045: the architect
writes, the Tech Lead gates, GWS publishes; the CR-056 cascade applies). The
decision itself was taken by the Architectural Committee of 2026-12-30 (chair's
verdict ACCEPT on Q1–Q7); owner ratification was assessed as not required — this
is a transport refinement inside the owner's own demand, not a policy reversal
(the disclosure: the owner's phrase «ещё один уровень делегирования» is read here
as a TRANSPORT level — the carrier instantiation of the existing group leader —
not a new authority tier; a literal authority tier would be the deputy-lead relay
CR-088 already rejected on record).
**Decided by:** Architectural Committee, 2026-12-30 — convened by the owner's
directive through L1; board tasks `16b75572` / `3f6f402e`, scope card `4db1728f`.
Chair: Agent Architect. Format honestly marked: a **written-positions committee**
— the chair himself runs as an in-process subagent whose realized tool set lacks
the dispatch tool (exhibit n=3 of the defect under deliberation), so a live
multi-agent convening was impossible from this runtime; the domain voices are the
case corpus: the L1 verdict card `99605843`, the practitioner's R16 facts
(`68969d87`; project kgate, cards `a8b794aa`/`8fcdcc80` cited by reference), the
QA freeze-pin precedent (`2a6116e2`), the catalog audit (`4a8f1f79`, `69316187`).
Formal validity rides the TL gate of the CR-045 review. Decision card: vesma
`04a127b1` (Full ID: `04a127b1-9955-467c-b181-9ac81c1d1ec7`).
**Author:** Agent Architect (chair of the committee), authored in the canon wave
itself per the owner's directive of 2026-12-30 (this deviates from the standing
"ADR authored by Tech Writer" convention — recorded here so the TW leg remains a
copy-edit option, not a blocker).

## Context

The owner's directive (verbatim, 2026-12-30): «синьор (начальник группы
разработки) не смог дать поручения и делегировать их своим
разработчикам-исполнителям… это большая проблема… стоит ввести ещё один уровень
делегирования специально в рамках сущность группа и связи СЕНЬОР-ИСПОЛНИТЕЛИ…
обдумай основательно… если надо — подключи архком».

Canon already prescribes the capability: CR-088 gives the group leaders the
`dispatch` duty (`runSubagent` or a board claim, never A2A), the machine source
`org-structure.yaml` resolves duties ⊆ grants green, and skill `dev-self-check`
already names the carrier leader as the default instantiation. The break was in
the fourth link — the runtime: the zcode-adapter withholds a fixed tool set
{Agent, Glob, Grep, ApplyPatch, WebSearch} from every in-process L3
instantiation regardless of the declared profile (measured n=1 and n=2, vesma
`69316187`; MCP tools pass as declared; the converter and the catalog stay
honest). A group leader instantiated as a subagent therefore physically could
not dispatch: the kgate practice showed the leader either stopping per CR-001 or
riding an unlabeled TL relay that distorted the chain metrics and silently lost
the iterative half of acceptance (329K tokens / 4.7 min overhead for one leaf;
R16 measurements).

## Decision

**D1 — Expected harness state.** While the runtime withholds the `agent` grant
from L3, an L3 group-leader instantiation is verification-only; this is an
expected runtime characteristic, not a GCW defect. The canon wording is
conditional ("while the harness withholds…") so a vendor change re-evaluates via
the probe, not via drift.

**D2 — Group-as-carrier leg.** Group fan-out is canonized as a leg of the
leader's L2 carrier instantiation (CR-084 transport columns): the leader runs as
a carrier session, the leaves are its own `runSubagent` instantiations; one
carrier per group per wave. The signature duty is unchanged — org authority
never depends on transport (CR-088); dispatch EXECUTION now explicitly does.
Compatibility: the CR-084 vertical model is respected (L2→its own L3, the
horizontal ban untouched); the CR-072 session card is registered by the main
session before dispatch; CR-064 board claim opens the leg.

**D3 — Carrier threshold.** Carrier is mandatory at fan-out ≥2 leaves OR a brief
expected to be refined while the leg runs. Below it, a single non-iterative
slice may ride the TL carrier verbatim as a labeled relay. The relay is
first-class, metric-visible fallback — never an anonymous detour.

**D4 — Transport dictionary (CR-089 grammar amendment).** The closed
`leader-sign:` domain extends to {`carrier:l2-*`, `subagent-of:*`, `relay:tl`}.
`relay:tl` REQUIRES `rel=<link>`; `rel=` on any other transport is FAIL; a
`subagent-of:` signature cannot attach dispatch evidence (structural after D1);
one measurable leg carries one transport value. Field count stays eleven — a
value-domain change, decided by this committee, delta documented in the
`test_grammar_fields_frozen` docstring (co-verify precedent `c672679b`); the
freeze base moves to the wave merge sha.

**D5 — Enforcement: CR-092, class M.** One append-only registry record
(CR-088/089/084 texts stand — the record wins on reading, CR-091 D9 doctrine):
carrier pins in `tests/test_org_structure.py` (dispatch ⇒ carrier-session ∧ L2,
with mutation negative), grammar goldens/negatives and a static
skill↔regex↔record consistency test in `tests/test_dev_selfcheck.py`,
`org-structure.yaml` carrier semantics comment (data unchanged), the
`agent-org-structure` instruction gains §Dispatch executability (generated block
regenerated by `gen_org_mapping.py`). CR-046 cause 3 (tooling gap: the harness
strip) and cause 4 (no enforcement: nothing checked realized grants) are closed
by the runtime probe: `make probe-grants`
(`scripts/probe_runtime_grants.py`) compares declared profile grants against the
realized L3 tool set and classifies the deviation against D1; once per wave
start and per harness bump; the wave gate reads the probe card. Full CI
automation of a closed vendor harness is an honest residual, not a fake pin.

**D6 — Separated lanes.** Catalog-side enumeration lag (vesma
usage_report/awareness/recall/ingest_url singletons missing from installed
fronts) is routed to the catalog owner (gcw-model-manager), not canonized as
architecture. The vendor ask (nested dispatch; at minimum Glob/Grep restored at
L3; stable grant enumeration) runs in parallel as a separate application; the
canon survives its landing by the conditional wording.

## Rationale

The owner's complaint was structural: the org layer promised delegation, the
runtime silently refused it. Three readings existed: a new authority tier
(rejected — CR-088 already rejected the deputy-lead relay as a fifth signature,
and the owner's floor «делегирование только руководству» is preserved only by
keeping leaves dispatch-free); making L2 the legal home of the existing duty
(chosen — the machine source already lists `[L2, L3]` for leaders and the skill
already defaults to a carrier leader; what was missing was the normative
binding: no threshold, no labeled relay, no runtime check); waiting for the
vendor (rejected — an external policy is not a plan). The threshold comes from
the practitioner's own measurement: the carrier wrapper costs more than the
relay for a single non-iterative leaf, while the relay's real loss is
qualitative (iterative acceptance dies on the round-trip). Metrics keep
comparability because every non-native channel is now a named transport value
with a required link.

## Alternatives considered

- **New authority level between group and leaf.** Rejected: fifth signer, pure
  relay, against CR-088's rejected-on-record deputy tier; the owner's phrase is
  satisfied by the transport reading (disclosed in Status).
- **Granting dispatch to leaves.** Rejected at intake (`16b75572` option 4):
  breaks the owner floor and the CR-089 signer grammar.
- **Catalog-side grant fix.** Refuted by direct measurement (`99605843`):
  profiles and converter already declare `agent`; the strip is runtime-side.
  Only the enumeration-lag remainder went to the catalog lane (D6).
- **Always-carrier for any dispatch.** Rejected: R16 economics (wrapper exceeds
  benefit for one non-iterative leaf; CR-034).
- **Token-cost threshold.** Rejected for now: no wave-1 baseline; anti-Goodhart
  (CR-091 D8 ratchet doctrine); candidate after the practitioner's CONTROL run.
- **Board-first fan-out as the primary channel.** Rejected: unnecessary per the
  practitioner, worse per-leaf session economics; the CR-088 board-claim clause
  stays for long-running/cross-session assignments.
- **Defer canonization until the vendor answers.** Rejected: blocks a ratified
  owner requirement on an external policy; the conditional wording plus the
  probe makes the canon self-amending.

## Consequences

- Positive: a leader asked to fan out has one named, testable, measurable way to
  do it; unlabeled relays become grammar FAILs; the CR-001 stop of an L3 leader
  is documented correct conduct, not a routine excuse.
- Costs: one carrier session per group per wave (CR-072 card + CR-064 claim —
  bounded by D3); grammar validators and mirrors widen slightly; `make
  probe-grants` joins the wave-start ritual.
- Honest limitations: the realized-strip fact is harness-version-scoped and
  re-read by the probe; author↔signer binding remains the documented R-10-class
  residual (R-11 territory, unchanged); CI cannot execute a live probe against
  the closed harness — the wave-gate card rule is the enforcement; the
  practitioner's CONTROL run is the first real datapoint for the threshold.
- Rollout: implementation is the `feat/group-delegation-executability` wave
  (CR-045 mechanics); publication with the train is GWS-only; kgate runs the
  CONTROL round after landing as acceptance evidence.

## References

- Canon: CR-092 (this wave), CR-088/CR-089/CR-084/CR-072/CR-064/CR-046 (standing).
- Committee protocol (team-local archive): `2026-12-30-group-delegation-executability.md`;
  decision card vesma `04a127b1`; board `4db1728f`, tasks `16b75572`/`3f6f402e`.
- Evidence: vesma `4a8f1f79`, `69316187`, `99605843`, `68969d87`, `2a6116e2`.
- Precedents: ADR-0045 (org contract, co-verify amendment path `c672679b`),
  ADR-0047 (append-only pointer doctrine, D9).
- Carriers: `org-structure.yaml` (+ duties comment), instruction
  `agent-org-structure` §Dispatch executability, skill `dev-self-check`
  (transport domain + leader gate), `tests/test_org_structure.py`,
  `tests/test_dev_selfcheck.py`, `scripts/probe_runtime_grants.py`,
  `make probe-grants`.
