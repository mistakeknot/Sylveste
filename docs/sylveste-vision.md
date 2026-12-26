# Sylveste — Vision

**Version:** 6.2<br>
**Date:** 2026-12-18<br>
**Status:** Active (supersedes v5.0 from 2026-04-11; reconciled with [PHILOSOPHY.md](../PHILOSOPHY.md) and the [Elench vision](alephspect-vision.md)). The [public roadmap](sylveste-roadmap.md) dates from September 2026 and does not yet track these goals.

---

> [!NOTE]
> **Names.** Since 18 December 2026, **Elench** is the one name for the learning and model-choice part. Earlier drafts called its two halves Alephspect and Alephrank. Packages keep the names they ship under: `interspect`, `interrank`, and `intercore` for Alephcore.

## The Pitch

**Start work anywhere. Pick it up anywhere. Know what happened.**

Sylveste is a lean control and evidence plane for builders coordinating AI agents across machines, clients, and subscriptions. You define outcomes, hard boundaries, and acceptance criteria. Sylveste routes work to an eligible upstream runtime, maintains single-writer custody through disconnects and long runs, binds verifiable evidence to the exact output, and surfaces one clear decision in any client—without reconstructing chat history.

Not a custom agent IDE. Not a sprawling plugin monolith. A thin, portable substrate judged by **independently accepted outcomes per hour of human attention**.

---

## Why This Exists

Even with strong frontier models and capable upstream harnesses, real multi-agent workflows fail in six recurring ways:

1. **Context dies across clients and disconnects.** Work started in one client and executed on another machine leaves behind chat fragments instead of authoritative ownership, artifacts, unknowns, and next actions.
2. **Specification and acceptance gaps dominate rework.** When code is cheap to generate, unclear premises and self-authored tests let agents execute the wrong spec cleanly.
3. **Long-horizon runs drift and lose custody.** Multi-hour runs face expiring authority, subagent fan-out, competing writers, hostile web/tool content, and uncertain external side effects.
4. **Control-plane sprawl hobbles strong models.** Hundreds of kilobytes of accumulated prose rules and multi-round static review rituals consume capacity on ceremony instead of building and verifying.
5. **Subscription pools and caches are managed blindly.** Real fleets operate under finite weekly subscription windows, cache-sensitive prompts, and hard provider safety boundaries—not infinite flat-rate APIs.
6. **Human friction goes unmeasured.** Teams rarely track *why* a human had to intervene, whether a route actually reduced rework, or whether a gate prevented escaped defects.

---

## Target Architecture (vs. Demonstrated Today)

Sylveste rides commodity upstream runtimes (stock multi-agent orchestrators, native provider CLIs, isolated sandboxes) through thin adapters rather than maintaining custom runtime forks. Four top-level concepts define the architecture:

- **Sylveste** — the platform (*start work anywhere, pick it up anywhere, know what happened*).
- **Aleph** — the thin operator surface where you inspect, try, and decide on work across the fleet.
- **Clavain** — the executable policy engine enforcing versioned `fleet-policy.yaml`.
- **Alephverse** — the small set of composable, independently usable **modular components** (`Aleph*`) powering Sylveste behind the scenes, each adoptable standalone with backwards-compatible legacy `Inter*` shims.

```
┌─────────────────────────────────────────────────────────────────────────┐
│  Operator Surfaces (thin, client-independent)                           │
│  T3 Code · Aleph (thin plugin on stock host) · Cujgel (try) · Citadel   │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    │  Cross-client delivery (Alephcom)
┌───────────────────────────────────▼─────────────────────────────────────┐
│  Portable Control, Policy & Evidence Plane                              │
│  Work & Owners (Beads) · Policy-as-Code (Clavain + fleet-policy.yaml)   │
│  Durable Runs, Custody & Receipts (Alephcore, fed by Alephstat hooks)   │
└──────────────────┬────────────────────────────────────┬─────────────────┘
                   │ receipts & outcomes                │ eligible routes
┌──────────────────▼──────────────────┐  ┌──────────────▼─────────────────┐
│  Learning & Selection               │  │  Commodity Execution Runtimes  │
│  Retrospectives & PR Proposals      │  │  Stock Orchestrators · Native  │
│  (Elench) → Route Ranking &         │  │  CLIs · Isolated Linux Guests  │
│  Pool Pacing (Elench, AgMoDB)       │  │  (target: zero custom forks)   │
└─────────────────────────────────────┘  └────────────────────────────────┘
```

### Capability Map & Current Maturity

| Capability (Function) | Canonical Name (Legacy Shim) | Demonstrated Today vs. Target |
| --- | --- | --- |
| **Work & ownership ledger** | `Beads` + **`Alephcore`** (`Intercore`) | **Demonstrated:** Beads tracks tasks/owners; local readbacks and receipts work. **Target:** Full portable cross-client work record and schema convergence. |
| **Executable policy** | **`Clavain`** + `fleet-policy.yaml` | **Demonstrated:** Versioned policy specification and offline admission/continuation tests. **Target:** Retire legacy prose rulings and load rules directly from config. |
| **Cross-client delivery** | **`Alephcom`** (`Intercom`) | **Demonstrated:** Key-based reply recovery across coordinator rotations. **Target:** Authenticated bidirectional remote dispatch and recovery across clients. |
| **Telemetry capture** | **`Alephstat`** (`Interstat`) | **Demonstrated:** Dispatch receipts and periodic pool quota sampling. **Target:** Complete per-request attribution, stage timestamps, and cache-hit metrics. |
| **Learning & retrospectives** | **`Elench`** (`Interspect`) | **Demonstrated:** Read-only evidence hooks and routing override prototype; automatic collection frozen since 24 December 2026. **Target:** Weekly friction digests, defect/disagreement census, PR-only rule cuts. |
| **Selection & pacing** | **`Elench`** (`Interrank`) + `AgMoDB` + Pool Pacing | **Demonstrated:** Automatic pool burn governor, offline native spread validation, deterministic replay. **Target:** Prospective matched route comparisons and live native spread. |
| **Operator UX & reporting** | **`Aleph`** · **`Cujgel`** · **`Citadel`** · **`Alephpath`** (`Interpath`) | **Demonstrated:** Offline thin `Aleph` plugin cutover verification; Citadel decision cards live. **Target:** Live stock-host cutover, Cujgel-to-Citadel revision-bound submit, and human-validated cross-project view. |

### `Alephverse` Modular Components vs. Frozen `Interverse`

Earlier iterations accumulated dozens of narrow `inter-*` plugins (`Interverse`). Only modular capabilities actively needed across clients graduate into the **`Alephverse`** (`Aleph*`)—each focused on one job, usable standalone or composed together, and carrying thin backwards-compatible `Inter*` shims until callers migrate. Untouched `Interverse` plugins stay frozen legacy and are archived cleanly rather than maintained. A rename confers no maturity guarantee—tier and support status live in a maintained compatibility registry.

---

## How One Job Flows End-to-End

1. **Frame & Ratify Criteria:** Set the objective, scope, hard limits, and acceptance criteria—written or ratified independently of the implementer (or explicitly marked exploratory when prototyping to discover criteria).
2. **Route & Bind Custody:** Resolve the current accountable owner, verify eligibility and live pool headroom, pick the shortest eligible route (including deterministic software or no model where appropriate), and bind one request key, target identity, and expiring authority window.
3. **Execute Under Continuous Safeguards:** Run in an isolated environment with mid-run checkpoints, budget/kill switches, subagent custody propagation, and strict confinement against untrusted web/tool content. Emit structured receipts via `Alephstat` → `Alephcore`.
4. **Verify & Admit:** Run independently ratified executable checks (tests, rollback proofs, live browser/device/journey checks) under the mechanically path-gated 2-tier gate in `fleet-policy.yaml`: mandatory cross-lab review and single-use admission for all executable/production code, CI/deploy, security/sandboxes, schemas, `AGENTS.md`/policy/prompt files, and live swaps; isolated automated verification alone only for mechanically `git diff`-verified pure docs (outside instruction/policy paths) or pure test/fixture additions with unchanged production hashes.
5. **Inspect & Decide Anywhere:** Recover exact state, artifacts, unknowns, and decision scope in any authorized client. Reconcile lost responses, stale authority, or uncertain external effects before retrying; within supported adapters, guarantee one accountable writer and zero silent duplicate effects.
6. **Learn & Shrink (`Elench`, planned):** Feed structured outcomes and human interventions into [Elench](alephspect-vision.md) so the harness sheds obsolete rules and validates better routes prospectively.

---

## What Sylveste Explicitly Rejects

- **Long-lived runtime or IDE forks** (target: thin `Aleph` plugin on stock upstream hosts and native clients).
- **A second decision inbox** (one revision-bound decision record across clients).
- **Maintaining dormant plugins** (`Interverse` frozen legacy; promote on touch only).
- **Silent live mutations, self-modifying safety gates, or bypassing provider safety refusals.**
- **Claiming unproven capabilities** (autonomous dispatch, bidirectional second-client origination, full per-request attribution, and human timed validation are not proven yet).

---

## Decisive Success Test for v6

One real interrupted job can be **originated in one client, executed via a different orchestrator through a forced disconnect and coordinator rotation, independently verified, safely decided from another client, and reconciled for uncertain/stale/hostile edge cases—with measurably less human effort** (targeting ≥30% less human review time and ≥50% fewer human coordination interventions per independently accepted outcome, with zero rise in serious defect escapes). Every subsystem must justify its existence against this test.
