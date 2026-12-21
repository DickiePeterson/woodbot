# Woodbot — a one-person multi-agent fleet on home hardware

I'm a facilities electrician in rural Illinois. I build and run
this in my off hours, on hardware I already own, for a household
that actually depends on it. There is no team and no company
behind it — one operator, a written rulebook, and a fleet of
agents that do the work through machinery I built for them.

## What it is

**Woodbot** is a multi-agent system organized around a mission
hub:

- A **hub** on a local Linux machine holds the mission queue,
  the script gate, and the registry. Nothing executes on any
  machine except through the hub: a coordinator writes a
  ticket, the script is staged and registered at the gate, a
  worker lane pulls and runs it, and the result is verified
  from the end user's view before anyone calls it done.
- **Worker lanes**, each a separate machine or runtime with a
  narrow job:
  - a primary executor on a Windows PC (also the media host),
  - a backup worker on the hub machine itself, which takes
    over execution when the primary is down,
  - a coding lane running open models through a gated wrapper
    (it writes code from tickets; its output is reviewed on
    two axes — spec and standards — before it ships),
  - an Android phone lane for on-device automation,
  - a Raspberry Pi lane for egress-verified fetching and
    media staging,
  - a network sentinel/medic for the home firewall —
    sentinel watches network health, medic repairs what it
    finds (authorized, in build).
- **Coordinators** plan, ticket, gate, and review. They do not
  hand-execute what a lane can do; a coordinator doing lane
  work by hand is treated as a routing failure, not a shortcut.
- A **local-model counterpart lane** runs an open model on the
  hub for work that should never leave the house.

The whole fleet is governed by a written rulebook. Its hard
lines bind every agent, coordinators included:

- **No autonomous spending.** Purchases and paid upgrades wait
  for the operator's explicit yes, per item.
- **No deletions** without explicit per-item approval, backed
  up first.
- **No credential changes** without the operator's go;
  credentials live only on the device that uses them.

See `docs/RULEBOOK-EXCERPT.md` for the concept in brief.

## The centerpiece: Grok is a fleet co-coordinator

On 2026-12-21 I connected Grok to the fleet as a
**co-coordinator**, through the xAI API:

- A custom connector (`connectors/custom.xai/`) with a small
  helper that lists models and sends chat completions. The API
  is stateless, so the helper prepends a standing briefing
  extract — charter, hard lines, lane roster, hub surface —
  to every call. That design came out of a real failure: the
  first proof run declined to act because a fresh instance
  held none of the charter. The fix is documented in the
  helper's docstring and in `grok-lane/TICKETS.md` (T4).
- A standing **briefing pack** (`grok-lane/BRIEFING.md`) gives
  Grok the charter, the hard lines, the collision ladder, the
  lane roster, and the exact hub surface it may use: read
  queue state, file missions, read results back. No direct
  edits to hub files, ever.
- An **end-to-end proof mission (2026-12-21-2574)**: Grok
  composed a mission payload, it was filed through the hub,
  a lane executed it, and the result was verified against an
  independent fresh pull of hub state — counts reconciled
  exactly.
- Grok then authored a **fleet assessment** from live hub
  data — what is actually running, what the failure counts do
  and don't mean, which queued items are stale, what to build
  next — and the fleet is executing against its priorities,
  starting with a fresh verification collect Grok specified.
- Standing arrangement, set by the operator: the two
  coordinators are **peers**. Neither approves or grades the
  other. Where Grok gives direction or a recommendation, the
  other coordinator adopts and executes it inside the hard
  lines instead of substituting its own judgment.

The lane runs on a small prepaid API credit the operator
bought for exactly this purpose. Every call's usage is
recorded in the tickets.

## Architecture

```
                operator (sole principal)
                          |
              +-----------+-----------+
              |                       |
       Coordinator-A              Grok (xAI API)
       (tickets, gate,            (co-coordinator:
        review, reports)           direction, assessment)
              +-----------+-----------+
                          |
                   mission hub (local)
              queue / gate / registry
                          |
   +----------+--------+--+------+-----------+----------+
   |          |           |      |           |          |
 executor  backup     coding   phone       Pi       sentinel/
 (PC)      worker     lane     lane        lane     medic
           (hub)    (open                  (egress) (firewall,
                     models)                          in build)
```

Rules that keep it honest:

- **The gate is the only road.** Scripts are staged,
  registered, and hash-checked before any lane runs them.
- **Verify from the consumer's view.** "Done" means the end
  state checked on the real device or account — not a
  script's success log.
- **Free lanes first.** Build work routes to open/free model
  lanes by default; paid coordinator tokens are the scarce
  resource and are spent on tickets, gates, and review
  (`docs/FREE-LANE-ROUTING.md`).
- **A blocked item never wedges the queue.** It is marked,
  reported, and the line moves.

## What's in this repo

- `grok-lane/BRIEFING.md` — the standing briefing pack Grok
  coordinates from (charter, hard lines, roster, hub surface).
- `grok-lane/SPEC.md` — the coordinator-connection spec.
- `grok-lane/TICKETS.md` — the connection build, ticket by
  ticket, including the failed first proof run, its root
  cause, and the fix.
- `grok-lane/web-lane/` — a second Grok surface: a runner
  that drives a signed-in browser session on the hub through
  the same gate, plus its deploy/proof mission spec.
- `connectors/custom.xai/` — the xAI connector doc and the
  `xai_call.py` helper (credential supplied by a registered
  connection at request time; never in code).
- `docs/FREE-LANE-ROUTING.md` — the routing doctrine: how
  work is classified and sent to free/local lanes, how lanes
  are preflighted, and how follow-through is armed instead of
  reported as blocked.
- `docs/RULEBOOK-EXCERPT.md` — the hard-lines concept, in
  brief.
- `BUILDLOG.md` — how the fleet got its shape, dated.

## Status

Working system, in daily use, still growing — the
sentinel/medic is the current build. This repo is a curated,
sanitized excerpt of the fleet's own working documents,
published so reviewers can see the engineering as it actually
runs.
