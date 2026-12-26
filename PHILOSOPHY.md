# Sylveste Philosophy

**Version:** 2.2 · **Date:** 2026-12-18<br>
The design bets, threat boundaries, and principles behind Sylveste. See [MISSION.md](MISSION.md) for why the project exists and [docs/sylveste-vision.md](docs/sylveste-vision.md) for the platform architecture.

Three principles, applied recursively:

1. **Every action produces evidence.** Durable, content-addressed, re-verifiable receipts—never just narrative claims.
2. **Evidence earns authority.** Trust is progressive and revocable; each scope requires demonstrated safety at the prior boundary.
3. **Authority is scoped and composed.** Small, accountable boundaries beat monolithic permissions.

---

## The Core Bet (2027 Horizon)

Four claims that guide architecture and should survive whether frontier models converge or specialize sharply:

1. **Minimal harness, durable substrate.** Strong models no longer benefit from heavy conversational scaffolding or hundreds of kilobytes of workaround prose. What fails in multi-hour, multi-client work is **infrastructure**: portable state, isolation, continuous authorization, crash recovery, and honest accounting.
2. **Specification quality and independent verification are the bottlenecks.** As code generation gets cheaper, deciding *what deserves building* and verifying *that it actually works* dominate cost. Executable tests, live journey checks, and property/fault checks beat multi-round static prose review—provided acceptance criteria are **ratified independently of the implementer** (producer-written tests alone can ratify producer misunderstandings).
3. **Policy belongs in versioned code, not append-only prose.** Hard boundaries are mechanically enforced and human-owned; tunable operational policy lives in versioned, tested configuration. Every workaround rule names the failure it prevents and carries an expiry trigger so the harness shrinks as models and runtimes improve.
4. **Thin adapters beat custom runtime forks.** Upstream agent runtimes and clients evolve faster than any single team can maintain a fork. Sylveste owns the portable control, continuity, and evidence contract and rides commodity upstream runtimes through thin adapters.

---

## Threat Model & Boundaries

Autonomous agents that browse the web, operate devices, read external repositories, and run for hours face adversarial failure modes by default:

- **Untrusted inputs never grant authority.** Webpages, documents, issue text, logs, and tool outputs are untrusted data. Retrieved content cannot authorize actions, alter scope, or override policy.
- **Secrets and private data stay confined at source.** Credentials remain isolated to their authorized execution context; private material crosses trust boundaries only under explicit scope. Receipts and logs must obey the same disclosure limits.
- **Supply-chain provenance is enforced.** Plugins, skills, and MCP servers load only from reviewed, versioned sources—never from ephemeral scratch or thread storage.
- **Irreversible external effects require explicit authorization.** Database backups cannot unsend a message, retract disclosed data, or undo destructive deletion.
- **Agents cannot modify hard invariants or their enforcers.** Safety boundaries are human-owned; improvement loops can propose workflow changes via pull requests, never weaken their own gates.

---

## Earned Authority & Policy

The goal is **human-above-the-loop**: the human owns priorities, hard boundaries, and product taste; agents execute, verify, and escalate only decisions that genuinely change what can proceed. Canonical autonomy and maturity scales live in [docs/canon/autonomy.md](docs/canon/autonomy.md) (cited there rather than restated inline).

**Binding hard boundaries** live in versioned fleet policy configuration (`fleet-policy.yaml`, never duplicated in competing prose). Seven human-owned hard invariants govern the fleet:

1. **No unapproved paid spend** — never incur paid API overage or unapproved external expenditure.
2. **Mechanically path-gated 2-tier verification** — mandatory independent cross-lab review and single-use admission for all executable/production code, CI/deploy scripts, auth/security/sandboxes, schemas, `AGENTS.md`/policy/prompt-instruction files, and any live install, swap, release, or cutover; isolated automated verification alone is permitted only for a mechanically `git diff`-verified allowlist (pure non-executable docs outside instruction/policy paths, or pure test/fixture additions with verified-unchanged production hashes, never self-declared by the author). Expanding automated-only verification to code PRs requires live defect-escape tracking and a separate ratified policy PR.
3. **Reversible backup before live swap** — capture a verified, restorable snapshot before mutating live host or database state.
4. **Honor provider safety refusals** — never retry around, substitute authors past, or bypass an explicit provider safety refusal.
5. **Data and credential confinement** — untrusted inputs never grant authority; secrets and private data remain confined to their authorized context.
6. **Explicit authorization for irreversible effects** — destructive deletion, external publication, and unrecoverable external communications require explicit authorization.
7. **Human-owned enforcers** — agents cannot modify hard invariants, escalation boundaries, or their enforcement code.

**Long-horizon runs require continuous authorization.** Multi-hour work cannot rely on a one-time launch check. Authority expires and revalidates at checkpoints; budgets, interrupts, and kill switches propagate into spawned subagents; uncertain external effects are reconciled before any retry.

**Distinguish evidence from authorization.** Passing a test or review proves a narrow technical claim about an exact revision or observed state—it never grants merge, install, or release authority on its own.

---

## Verification, Measurement & Closed Loops

**Reasoning & verification allocation.** Use frontier reasoning where premises are uncertain, blast radius is broad, or judgment is independent; keep it engaged during exploratory prototyping where acceptance criteria are still emerging. Route settled execution to the cheapest eligible model—or deterministic software with no model at all—that clears the independently ratified acceptance bar. Distinguish **premise/capability failures** (escalate or redesign) from **operational failures** (locks, stale coordinator IDs, auth—fix mechanically in infrastructure).

<a id="the-oodarc-lens"></a>
**Continuous reflection and compounding.** Every work cycle observes authoritative state, acts within scoped authority, records re-verifiable receipts, reflects on discrepancies between expected and observed outcomes, and preserves durable fixes or rule deletions in authorized artifacts (existing OODARC telemetry anchors and event identifiers remain backwards-compatible).

**Re-verifiable receipts.** Every consequential action records observed inputs, actor, model/effort, environment, target state, artifacts, and outcome. For git work, bind exact commit/patch digests; for browser, device, or SaaS work without a git SHA, bind target, account, preconditions, authorized action, and independently confirmed post-state. Missing or truncated telemetry stays explicitly `UNKNOWN`.

**Measurement rules:**
- **Canonical North Star:** **Independently accepted outcomes ÷ measured human-attention hours**, paired with **human interventions per accepted outcome** (reported separately, never summed into one denominator). Merged code is not automatically *independently accepted*.
- **Outcomes over proxies, anti-Goodhart by design:** Pair speed, token, and cache-efficiency metrics with independent defect-escape / recall checks and measured reviewer disagreement rates (cross-lab labels do not guarantee uncorrelated errors).
- **Instrument consequential decisions, not every helper:** Apply closed-loop calibration (*conservative default → collect actuals → validate against incumbent prospectively → default remains fallback*) where real volume justifies it, not as mandatory bureaucracy on trivial code.

**Wired or it doesn't exist.** Tested code with no runtime caller is inventory, not capability. Ship into a real execution path, observe it working, and verify its impact before adding more layers.

**Failure & recovery.** Design for fast, safe recovery rather than mythical zero-failure: isolate writes, trip circuit-breakers on repeating deterministic failures, reconcile before retrying, and preserve single-writer custody across disconnects and coordinator rotations.

**Disagreement & self-building.** Disagreement between independent verifiers—or between observed receipts and an agent summary—is high-value signal. Recurring non-judgment human interventions (policy collisions, lock errors, stale routing) are harness bugs to delete permanently.

---

## Scope, Shipping & Legacy Hygiene

- **Shipping:** The goal is faster *safe* shipping, not more ceremony. Match verification rigor to mechanical path/effect risk under `fleet-policy.yaml`; expanding the automated Tier 2 lane to reversible code changes requires live defect-escape tracking and a separate ratified policy PR.
- **Modular components & lifecycle boundary (`Alephverse` vs. `Interverse`):** In Sylveste, **Aleph** is the thin operator surface and the **Alephverse** is the small set of composable, independently usable modular components (`Aleph*`, preserving backwards-compatible `Inter*` shims) that power it. Untouched `Interverse` plugins remain frozen legacy and are archived cleanly rather than maintained indefinitely. Detailed brand rules live in [docs/canon/brand-architecture.md](docs/canon/brand-architecture.md).
- **No end state:** As models improve, the harness should get *smaller* while verification and evidence get stronger.
