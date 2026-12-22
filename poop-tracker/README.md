# Dog Poop Tracker

**Status: built and dry-proven on staged snapshots (2026-12-22).**
Waiting on one household step — the camera NVR login — to go live on
real yard events. Marker alerts are staged dark until the family has
approved the message templates. (This folder itself is published
only when the operator says publish.)

## What it does

A small, stubbornly literal yard-keeping system for a family dog
(Lucy) and the two boys whose job is the yard:

- **Counts the turds.** Yard-camera snapshots are read by a vision
  model; every distinct pile becomes a tracked instance with a
  position and a first-seen time, so photographing the same pile
  twice never counts it twice.
- **Counts the pickups.** When a tracked pile is gone in two
  consecutive clear snapshots, that's a pickup — recorded with the
  time it was noticed. Nobody is named as the picker-upper unless an
  event actually supports it; the record just says "picked up."
- **Keeps the ledger.** Outstanding piles, total dropped, total
  picked up, per-day counts — one Markdown file, regenerated from
  state after every snapshot.
- **Marker alerts.** When the outstanding count crosses a marker —
  heads-up at 3, too-much at 5 — the boys and their mom get a
  Messenger note listing exactly what was missed (each pile's spot
  and how long it's been out there, oldest first). At 8 outstanding
  the yard is at capacity and the alert opens with the household's
  own words: **DANGER, DANGER**. Alerts fire on upward crossings
  only, with at most one reminder a day while over a marker — no
  nag-spam — and one good-job all-clear when the yard is back under
  control.
- **Scene-of-the-crime stills.** A rolling collector watches for
  Lucy being taken out and saves the best frames, ranked: the act
  itself or the fresh evidence first, then cleanup duty, then
  general outing shots. A still that shows a fresh pile
  cross-registers as that pile's first sighting in the ledger.

## How it works

- **Free-model-only vision.** Everything runs on a local
  open-weights vision model (Moondream, 1.7 GB) served by Ollama on
  a home hub. There is no paid API code path in the program at all;
  total spend is $0. The build report in this folder publishes the
  model's measured accuracy on the proof set — including where it
  miscounts. It is a weak counter; the tracker around it is built
  to degrade gracefully (two-confirmation pickups, fail-closed
  reads, low-confidence sightings labeled in the ledger).
- **Event-driven stills only.** No video processing, no continuous
  inference — a snapshot is read when a yard event produces one,
  plus at most a couple of scheduled sweeps a day.
- **Built on the yardbot rails.** Snapshot spool, relay and state
  patterns match the home's existing camera-alert bot; the tracker
  is its own module with its own notify path.
- **The footage reality check.** The build started with a scan of
  the "existing footage" on the hub — which turned out to be a
  30-second generated test pattern looped by a pilot camera config,
  proven byte-for-byte. No real yard footage existed to scan; the
  real cameras live on the NVR, and both the tracker and the stills
  collector are written to switch to NVR events the moment that
  login is provisioned, with no redesign.

## Files

- `SPEC.md` — the full design: counting, markers, stills, cadence.
- `BUILD.md` — the build report: model evaluation with real numbers,
  proof results, the alert templates verbatim, incidents included.
- `LEDGER.md` — the live ledger (starts at zero; the proof ledger
  is in `BUILD.md`'s appendix).
- `code/` — the tracker, the stills collector, and the relay.
  Deployment identifiers (message thread IDs, the NVR login) are
  placeholders here by design; the running copies live on the home
  hub.

## Privacy

First names only. No credentials, no message IDs, no precise
address, no camera auth material — in this folder or anywhere in
the repo.
