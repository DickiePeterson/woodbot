# Dog Poop Tracker — SPEC

Adny's order, 2026-12-22 11:44 CST: "Dog poop tracker, notifications go
to the boys, count terds, count pickups, free model only." Plus five
additions the same morning: scan the existing footage (11:54), classic
stills of the boys taking Lucy out (11:56), the stills as a rolling
task (11:57), stills prefer the scene of the crime (11:57), marker
alerts to the boys AND their mother with a DANGER, DANGER top level (12:03),
and publish to GitHub when it lands (12:08).

## What it is

A small module that watches yard-camera snapshots, counts distinct
dog-poop piles in the yard, remembers each pile so it is never counted
twice, notices when a pile disappears (a pickup), keeps the ledger,
tells the two boys and their mother where things stand, and collects "scene of
the crime" stills of Lucy being taken out. It is its **own module**
with its own notify path — built on the yardbot rails (same spool/
record style, same SSH relay pattern, same hub home pattern) but
independent of yardbot: **this build does not touch
`boys_sends_enabled`** and the yard-mess templates stay dark, exactly
as the merge ruling requires. Notifications for THIS tracker were
authorized by the order itself.

## Hard constraints (from the order)

- **Free model only.** All vision runs on a local open-weights model
  served by Ollama on the hub. There is no paid-API code path in the
  program at all — nothing to accidentally spend with. Meter: **$0**.
- **Event-driven stills only.** No video, no continuous inference. The
  model is loaded per snapshot (`keep_alive: 0`) and unloads after.
- **Camera settings untouched.** Snapshots are read-only inputs.
- **No identity guessing.** A pickup is "picked up." If a person was
  in the yard shortly before a pickup was confirmed, the record says
  exactly that — never a name. The stills collector likewise never
  identifies which boy is in a frame (no facial recognition anywhere);
  its manifest records "present — not identified."

## Vision model — and its measured limits

- **moondream** (Moondream2, open weights), pulled free from the Ollama
  registry onto the hub on 2026-12-22: **1.7 GB** on disk. None of the
  nine pre-installed Ollama models can see images at all. A second
  free model, qwen2.5vl:3b (3.2 GB), was also pulled and evaluated as
  an alternative; see BUILD.md for why it was not adopted (it could
  not complete a single evaluation on the saturated hub — concurrent
  loading beside moondream also triggered a kernel OOM that killed an
  unrelated model's runner; the operating envelope below is the
  lesson).
- **Operating envelope (binding):** never load two vision models
  concurrently; never load a vision model while a large text model is
  resident; check free memory before a load. Production calls are
  sequential by design and fail closed under memory pressure.
- **Protocol v2 (what actually ships):** moondream's full-frame JSON
  counting proved unreliable in testing (2 of 5 piles on the proof
  yard; schema improvised run to run — word rows in one run, float
  y-coordinates and a stray quote in the next), and every positional
  output it produces is noise (a strip containing ONE real pile
  returned four float "rows"; a positions-first protocol turned that
  noise into 10 phantom piles — measured, then scrapped). What
  carries signal, measured repeatedly: the **prose point-and-count
  total** (exact on the proof yard in every test) and the per-strip
  **count fields**. The shipped protocol:
  1. The snapshot is cut into 3 vertical strips (PIL); each strip
     gets a fixed count-only JSON prompt. An unparseable strip fails
     the snapshot closed.
  2. A full-frame prose "point at each pile" read sets the **total**.
  3. The strip counts only **distribute** that total across the
     three columns (largest-remainder rescale, deterministic).
     Disagreement ≥ 2 between the prose total and the strip sum
     flags the sighting **low-confidence** in the ledger record.
  Positions are therefore column-level ("left side of the
  back_yard") — the finest granularity this free model can honestly
  support.
- Full measured numbers — every test, as it scored — are in BUILD.md.
  The honest summary: this free model is a weak counter. The state
  machine (below) is built so a weak counter degrades gracefully:
  nothing is ever double-counted silently, pickups need two
  confirmations, and low-confidence reads are labeled in the record.

## How counting works (no double-counts)

1. A snapshot arrives in `~/poop-tracker/inbox/` as `<name>.jpg` plus a
   sidecar `<name>.json` (`camera`, `zone`, `ts`, `source`,
   `person_event`). In production these are yardbot's yard-zone event
   snapshots (dog/pet or person events) and up to two scheduled yard
   sweeps a day; until the NVR credential lands, the inbox is fed by
   staged snapshots only. A failed snapshot (vision error, yard not
   visible) **stays in the inbox** and retries next poll — an outage
   never eats evidence, and counts never change on a failed read.
2. Detections are counted per **column** (`left` / `center` /
   `right`) of the zone — see the vision section for why columns are
   the honest granularity.
3. Instances live in zone+column slots. The oldest `detected` slots
   in a column count as seen this round (their `last_seen` updates);
   a count above the slot count creates new instances (`T-001`,
   `T-002`, …) with zone, column, a plain-words position ("left side
   of the back_yard"), first-seen time, and the snapshot reference;
   a count below it accrues misses on the **newest** slots first —
   so the oldest pile's age in the missed list is never retired by
   a count dip, and a phantom fresh pile self-retires as a pickup
   instead of haunting the ledger. **Total dropped** increments only
   for genuinely new instances.
4. **Pickups:** an outstanding instance missing from a clear snapshot
   of its zone increments a miss counter; at `pickup_confirmations`
   (default **2**) consecutive clear misses it is recorded as picked
   up, with the time and the confirming snapshot. Two confirmations
   are required so one bad model read can't fake a pickup. If the
   yard isn't clearly visible, no counts change at all — the tracker
   fails closed.
5. Every processed snapshot regenerates **LEDGER.md** from state:
   outstanding piles (positions + ages), totals dropped / picked up,
   per-day counts.

## Markers and alerts (addition 5 — staged dark)

Markers sit over the **outstanding** count. Defaults proposed for
Adny to tune:

| Level | Outstanding | Template |
|---|---|---|
| 1 — heads-up | ≥ 3 | `marker_heads_up` |
| 2 — too much | ≥ 5 | `marker_too_much` |
| 3 — YARD AT CAPACITY | ≥ 8 | `marker_capacity` (header: **DANGER, DANGER**) |

Rules:

- An alert fires on **crossing a marker upward** only — not on every
  new pile. Crossing from below level 1 straight past two markers
  fires only the highest crossed level's alert.
- Every alert lists **what was missed**: the outstanding piles,
  oldest first, each with its position and age ("out for 2 days
  3 hrs") — actionable, not just a number.
- Crossing back down to level 0 (all markers cleared) sends one
  **all-clear / good-job** note (`marker_all_clear`). Intermediate
  downward crossings are silent.
- **Cadence guard:** while the count stays at or above the last
  alerted level with no improvement, at most **one reminder per day**,
  sent with the morning's first processed snapshot at/after 07:00
  local (`marker_reminder`).
- Recipients: **the two boys, and their mother** (individual Messenger
  sends, this tracker's own notify path).
- **Staged dark:** marker records spool with status `held_dark` while
  `marker_alerts_enabled` is false (the shipped default) — they are
  printed in the relay for Adny and never sent, even with `--send`.
  Nothing sends until the tracker is live AND Adny has approved the
  templates (verbatim in BUILD.md).
- The per-event notes (new piles / pickup / clean yard) ride the
  same spool for the boys; the clean-yard note fires only when a
  pickup takes outstanding to zero.

## Lucy stills — rolling, scene-of-the-crime first (additions 2–4)

`lucy_stills.py` is a repeatable, watermark-driven collector (a
30-minute cron invokes it; it is quiet and idempotent):

1. Each run scans footage/events **since the last watermark** (state
   file beside the script), sparse-samples candidate segments (at
   most one per 10-minute bucket per camera), extracts frames, and
   **hash-dedupes before classifying** — looped or static footage
   collapses to a few unique frames instead of burning model calls.
2. The same free local model classifies each unique frame (dog?
   person? dog squatting? turd visible? cleanup in progress?).
3. Selection prefers the **scene of the crime**. Ranking: (1) **act**
   — Lucy mid-squat, or **evidence** — a fresh turd clearly in frame;
   (2) **cleanup** — a boy at the spot with bag/scoop; (3) **outing**
   — Lucy + boy in the yard generally. Each still is tagged in the
   manifest with what it shows (`act` / `evidence` / `cleanup` /
   `outing`), timestamp, camera, source clip, and boy presence as
   "present — not identified" (never a name, never a guess).
4. Winners spool to `lucy-stills-outbox/` with `manifest.jsonl`; the
   run's last output line is `NEW=<n>` or `NONE` so the cron can
   deliver only when there is something new.
5. **Cross-registration:** an act/evidence still with a visible fresh
   turd is a first-sighting for the ledger — it is dropped into the
   tracker's inbox with provenance `source="lucy-stills"` and flows
   through the same instance-matching, so it is never double-counted
   when a camera snapshot later sees the same pile.
6. **Source swap:** today the collector reads the local Frigate
   recording store. When the NVR credential lands, the same script
   points at NVR-sourced events/snapshots (yardbot spool records) —
   the `--source nvr` path is already written; only the credential
   and the channel→zone map are missing. No redesign.
7. **Real stills are NVR-gated (learned 2026-12-22, the hard way):**
   Frigate's only camera is the `test` pilot loop, so the collector
   **excludes the `test` camera at the source** (`--exclude-cameras`,
   default `test`) and treats it as no-source. Until the Reolink
   credential lands, the honest output of a run is **NONE with a
   test-only-source note in the run's state notes** — never a spooled
   test frame. (The 13:57 run spooled a color-bar frame the model
   hallucinated a full tag set on; the cron worker caught and
   withheld it, and that failure is why this rule exists.) As a
   second net, any frame that does reach extraction is screened by
   a deterministic test-pattern detector (flat-run fraction —
   measured 0.663 for the pattern vs 0.002 for real photos,
   threshold 0.35) and rejected before classification or spooling.

## Existing-footage scan (addition 1) — finding

The only existing footage on the hub is the Frigate **test loop**:
one `test` camera re-recording a generated 30-second test-pattern
MP4 (`test.mp4`, stream-looped). The ~18 GB / ~5,986 stored segments
are that loop re-recorded (segment sizes alternate between exactly
two byte counts; a frame extracted from a stored segment is
byte-identical to a frame from the source MP4; the Frigate event
count is **0** — there has never been a real event). **There is no
real yard or dog footage on this box to scan** — no turds to find and
no Lucy outings to pull stills from, and none were manufactured. The
stills collector's first run still executes against this store
(sparse-sample → hash-dedupe collapses the loop → classify → expect
`NONE`), proving the rolling mechanism end-to-end with its watermark
at the end of the scanned window. Real footage lives on the Reolink
NVR behind the pending credential; the moment it lands, both the
tracker and the stills collector light up on real events.

## Files

- `poop_tracker.py` — the tracker (stdlib + PIL), runs on the hub as
  the `poop-tracker.service` systemd user service, home
  `~/poop-tracker/` (`inbox/`, `snaps/`, `spool/`, `processed/`,
  `state.json`, `LEDGER.md`, `config.json`).
- `lucy_stills.py` — the rolling stills collector (VM-side driver,
  hub-side frame extraction + classification).
- `relay_drain.py` — VM-side drain (SSH, cursor state in
  `relay-state.json`), mirroring yardbot's relay. Default dry;
  `--send` delivers; `held_dark` records never send.
- `config.json` — model, zones, confirmation count, markers,
  notify flags.
- `install.sh` + `poop-tracker.service` — hub install, mirroring
  yardbot's.
- `proof/` — the labeled synthetic proof set (before / after / clean)
  and the proof ledger.

## What lights it up

The same single step as yardbot: the NVR login file on the hub
(Adny's step, R-03). Once yardbot carries real yard events, its
yard-zone snapshots feed this tracker's inbox, the stills collector
switches to NVR events, and the counts go live. Until then the
tracker runs — and was proven — on staged snapshots, and the marker
alerts stay staged dark pending Adny's template approval.

## GitHub

A sanitized copy of this project (this SPEC, the build report, the
code with deployment identifiers replaced by placeholders, and a
public README) is prepared under `github-publish/poop-tracker/` in
the project dir for Adny's public woodbot repo. **The publish is
held until Adny says publish** (Grok rundown #8 correction,
2026-12-22) — the package is ready; nothing has been pushed. No
credentials, no thread IDs, no precise address, no camera auth
material ever goes in the repo; people appear by first name only.
