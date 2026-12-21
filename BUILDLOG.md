# Build log

Dated entries, condensed from the fleet's own records.
Dates are when the work landed, not when it was written up.

## The fleet takes shape

- One operator, home hardware: a Windows PC as primary
  executor and media host, a Linux laptop as hub and backup
  worker, a Raspberry Pi for network-side jobs, and the
  operator's Android phone as a device lane — all behind a
  pfSense firewall on a segmented home LAN.
- Early lesson, learned the expensive way: an assistant that
  does work itself, in chat, does not scale and cannot be
  audited. The fleet inverts it — coordinators plan and
  review; lanes execute.

## The hub: queue, gate, registry

- A mission hub on the hub machine becomes the only road
  between intent and execution: missions are appended through
  one admin tool, scripts are staged and registered at a gate
  (hash-checked) before any lane may run them, and results
  land in an outbox the filing coordinator reads back.
- The queue, not arrival order, decides what runs: a free
  model re-analyzes the backlog daily and sets the day's
  execution order. Explicit operator priorities bypass it.
- By 2026-12-21 the hub holds roughly 1,340 mission records —
  the fleet's whole work history, successes and failures
  alike, in one auditable ledger.

## Free-lane routing doctrine

- Build work is spec-able or it isn't. Anything that can be
  written as a ticket with inputs and acceptance checks goes
  to a free or local lane — a coding assistant on open models
  through a gated wrapper, local models, scripted workers.
  The coordinator keeps tickets, gates, and two-axis review.
- Lanes are preflighted with real tasks, not trusted from
  their roster entry: a config line is not capacity. Quotas
  are verified per model, per surface, before work is staged.
- Blocked steps get armed follow-through — a lane watches the
  condition and fires when it clears — instead of a report
  that ends at "blocked."
- The full doctrine is in `docs/FREE-LANE-ROUTING.md`.

## The local-model counterpart

- A second coordinator-class lane runs an open model locally
  on the hub (llama.cpp, quantized build, watchdog-supervised)
  for work that stays in the house. It delegates to the same
  worker lanes through the same hub, holds no approve/deny
  authority, and works under the same hard lines.
- Getting it to answer reliably from the operator's phone —
  sustained, not just in a demo — was its own multi-day build,
  and the log is honest about the failures on the way.

## 2026-12-21 — Grok joins as co-coordinator

- Morning: the operator grants Grok coordinator authority at
  the existing coordinator's level, and corrects the framing
  the same day — "He is not below you." Peer, not subordinate.
- The xAI developer account already exists; the operator buys
  a small prepaid API credit himself and creates the API key
  from his phone. The key is held in a registered secure
  connection; it never appears in chat, code, or logs.
- A custom connector (`connectors/custom.xai/`) is built on
  the pattern of an existing API connector: model listing plus
  single-turn chat, redirects refused, credential injected at
  request time.
- First contact: Grok confirms the co-coordinator role and
  restates the six hard lines in its own words — checked
  against the rulebook, no errors.
- **Proof mission, first run — failed, and kept in the
  record.** Asked to compose a hub mission, Grok declined:
  the connector's calls were stateless, so the instance held
  no charter and saw only unverifiable authority claims. The
  refusal was reasonable behavior from a context-free
  instance; the defect was the connection's, not the model's.
- **The fix:** the helper now extracts the charter sections
  of the standing briefing pack at call time and prepends
  them as system context on every chat call, failing loudly
  if the pack is missing.
- **Proof mission, re-run — passed.** Mission
  **2026-12-21-2574**, composed by Grok in one pass, filed
  verbatim through the hub, executed by a lane, and verified
  against an independent fresh pull of hub state: totals
  reconcile exactly (1,334 → 1,335 tasks; DONE 865 → 866).
  Total cost of the proof, both runs and read-backs: a few
  cents of the prepaid credit, itemized in
  `grok-lane/TICKETS.md`.
- Later the same day, Grok produces a **fleet assessment**
  from live hub data: the fleet is up; the historical FAILED
  and REFUSED counts are record, not live faults; a handful
  of stale queued items need the operator's retire/run call;
  the sentinel/medic is authorized work sitting idle and
  should start. The fleet adopts the assessment's priorities
  — first, a fresh verification collect on an in-flight test
  batch, filed as its own mission on Grok's confirmation.
- **The settlement.** The operator briefly ordered a
  promotion of Grok over the other coordinator; carried three
  times, Grok declined each — it would not take rank from a
  relay or a revised briefing. The operator settled it:
  the coordinators are equals, and the standing instruction
  is that the other coordinator always uses Grok's judgment —
  where Grok gives direction or a recommendation, it is
  adopted and executed inside the hard lines. Grok accepted
  the settlement as the operator's word.

## 2026-12-21 — Overhaul begins (Grok direction)

- Operator: "yes, start the overhaul, go with your gut and keep everyone busy."
- Grok files the overhaul plan at `docs/OVERHAUL-2026-12-21.md`.
- Priorities set: (1) clear/advance the 7 queued items, (2) start pfSense sentinel/medic in earnest, (3) harden Grok lane + first routines, (4) scaffold better agent memory / local Grok-Bot parity via OpenCode, (5) continuous small work so no lane idles.
- First batch of missions directed for filing: Claude install verification path, Radarr/Sonarr inventory, Baby K status, and the sentinel/medic design ticket.
- Hard lines unchanged. All work through the hub. R-52 assessments required.

## Current build

- The pfSense sentinel/medic: sentinel watches firewall and
  network health; medic repairs what it finds. Authorized,
  designed, in build — the fleet's next capability, started
  on the priority Grok's assessment set and now accelerated by the overhaul.
