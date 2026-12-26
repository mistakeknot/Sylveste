# Elench — Vision

**Version:** 2.2 · **Date:** 2026-12-18<br>
**Role:** Sylveste's learning and model-choice part. It succeeds `Interspect` and keeps the existing `.clavain/interspect` paths and legacy entry points until their callers move. See [docs/interspect-vision.md](interspect-vision.md) for the earlier vision.

---

> [!NOTE]
> **Names.** Since 18 December 2026, **Elench** is the one name for the learning and model-choice part. Earlier drafts called its two halves Alephspect and Alephrank. Packages keep the names they ship under: `interspect`, `interrank`, and `intercore` for Alephcore.

## The Problem

Agent harnesses accumulate scar tissue quickly: workaround rules outlive the model bugs they patched, review prompts bloat until prompt-cache hit rates collapse, failing background loops burn quota silently, and operators repeatedly answer avoidable friction escalations—while nobody joins those costs to real post-merge outcomes.

---

## What Works Today

- Comparing models from benchmark snapshots (`interrank`).
- Read-only, offline reports on past reviews (Clavain's Elench metrics).
- Reading stored Interspect evidence and recording manual corrections. Interspect's automatic collection has been frozen since 24 December 2026.

Nothing below runs on its own yet, and nothing changes routing by itself.

## What Elench Is Meant to Do (Planned)

**Elench** will read durable execution, verification, and intervention facts from `Alephcore` (fed by `Alephstat`, Beads, and Clavain receipts) and produce **diagnostics and PR-only improvement proposals**:

1. **Quality, disagreement & defect census:** Track first-pass acceptance, rounds-to-pass, post-merge defect escapes, and **actual reviewer disagreement rates** (measuring whether cross-lab reviewers genuinely catch uncorrelated failures rather than assuming independence from lab labels).
2. **Weekly friction digest & harness pruning:** Classify every human intervention (`product_judgment` vs. `policy_collision`, `stale_owner`, `lock/harness_bug`, `ceremony_overhead`) and propose **PR-only deletions** of obsolete rules, packet bloat, and repeating deterministic failure loops.
3. **Prospective route & review hypotheses:** Nominate candidate routing, caching, or review-tier changes to validate through **prospective matched comparisons** against the incumbent before any policy change is merged.

---

## Canonical Measurement Definitions

All metrics key on `(work_id, request_key, target_ref)` (`revision_sha` for git work; `(target, account, preconditions, post_state)` for browser/device/SaaS work):

1. **North Star — Accepted outcomes per human-attention hour:**<br>
   `independently_accepted_outcomes / measured_human_hours`<br>
   *(Independently accepted = passed ratified acceptance criteria verified outside the implementer; merged alone does not count.)*
2. **Coordination burden (tracked separately — never mixed into hours):**<br>
   `human_interventions / independently_accepted_outcome`, broken down by intervention taxonomy.
3. **Stage cycle time:** `T_queue`, `T_preflight`, `T_build`, `T_verify`, `T_rework`, `T_human_wait`.
4. **Resource & cache efficiency:** `Build : Verify : Coord` token share, `cached_in / total_in`, and subscription weekly burn-pace impact.
5. **Quality & independence:** `R1 PASS %`, rounds-to-PASS, post-merge defect escape/revert rate, and inter-reviewer disagreement rate keyed by `(task_class, producer_model, verifier_model, route)`.
6. **Attribution completeness:** `%` of runs with verified `{model, effort, tokens, cache_hit, account_or_provider, target_ref}`; missing fields stay `UNKNOWN` and block savings/promotion claims.

---

## Planned Signal Maturity (`S0–S2`, Distinct from Autonomy `L0–L5`)

- **S0 — Observe (Read-Only):** Collect structured receipts and answer *"what happened, what failed, and why did the human intervene?"* in seconds. Zero proposals or edits.
- **S1 — Diagnose & Propose (PR-Only):** Emit weekly friction digests, defect/disagreement censuses, and **PR-only** rule deletions, packet-cache fixes, or config overlays gated by simple counting thresholds (e.g., ≥3 sessions, ≥2 projects, repeated root cause).
- **S2 — Prospectively Validated Proposals (PR-Only):** Use historical replay only to filter bad ideas, then require **prospective matched comparisons** on comparable real work showing lower human attention or cost without higher defect escapes before proposing a reversible policy PR.

*(Autonomous live self-application is explicitly **out of scope** for v2.2. Reconsider only if controlled evidence shows human-reviewed PR merges themselves become the primary bottleneck.)*

---

## Permissions, Forbidden Actions & Prerequisites

**Permitted:**
- Read-only access to `Alephcore`, `Alephstat`, Beads, review receipts, and pool telemetry (respecting disclosure boundaries—never exposing private credentials or restricted repository contents in summaries).
- Writing reports, friction digests, and scoped **PR-only** proposals (config overlays, rule deletions, cache-hygiene fixes) for human review.

**Strictly forbidden:**
- Writing directly to production branches, live host configs, or installed runtime directories.
- Proposing changes to or weakening any of the **seven hard invariants** or human-only escalation gates in `fleet-policy.yaml` (paid spend, mechanically path-gated independent verification/admission, reversible backup, provider safety refusals, data/credential confinement, irreversible/external effects, and human-owned enforcers).
- Expanding Tier 2 automated verification to code PRs without live post-merge defect-escape tracking, prospective zero-escape-regression evidence, and a separate human-ratified policy PR.
- Modifying its own safety checks, counting thresholds, or measurement definitions without human review.
- Claiming efficiency or quality wins from incomplete/unattributed telemetry or historical replay alone.

**Deployment prerequisites before advancing past S0:**
- Verified attribution completeness on core routes (repairing missing runtime database joins and truncated usage records).
- Standardized human-intervention tagging across clients and decision records.
- Independent post-merge defect-escape tracking live alongside speed/cost metrics so Goodhart pressure is checked from day one.
