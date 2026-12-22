# Dog Poop Tracker — BUILD REPORT

Built 2026-12-22 under Adny's order (11:44 CST) and its five
additions. **Spend: $0.** Every model call in this build ran on a
free local model on the home hub; there is no paid-API code path in
any of the three programs. No purchases, no deletions, no camera
settings touched.

## What was built

- `poop_tracker.py` — the tracker (stdlib + PIL): snapshot inbox →
  free-model counting → persistent per-pile instances → pickups →
  LEDGER.md → spool records in yardbot's style. Runs on the hub as
  the `poop-tracker.service` systemd user service.
- `lucy_stills.py` — the rolling scene-of-the-crime stills collector
  (watermark-driven, idempotent, prints `NEW=<n>` or `NONE`).
- `relay_drain.py` — VM-side relay: prints Adny's alert blocks and
  (only with `--send`) delivers the boys'/their mother's copies by Messenger.
  Default is dry. `held_dark` records never send.
- Marker alerts to the two boys **and their mother** over the outstanding
  count (heads-up ≥3, too much ≥5, YARD AT CAPACITY ≥8 with the
  **DANGER, DANGER** header), upward crossings only, missed-pile
  list in every alert, one reminder/day cadence guard, one all-clear
  on return to zero — **all staged dark** (`marker_alerts_enabled:
  false`) until Adny approves the templates below.

## The free model — evaluation, with the numbers as they landed

Pre-installed Ollama models on the hub: **none of the nine can see
images** (all text-only). Two free vision models were pulled from
the Ollama registry:

| Model | Size | Outcome |
|---|---|---|
| moondream (Moondream2) | 1.7 GB | Adopted — the only model that completed evaluations |
| qwen2.5vl:3b | 3.2 GB | Not adopted — never completed a single test (below) |

**⚠️ OOM incident (12:06 CST):** loading qwen2.5vl:3b while
moondream was running, on a hub already holding two large
llama-servers, triggered the kernel OOM killer, which killed
Ollama's qwen3:8b runner (6.37 GB RSS). Ollama itself recovered; the
household's own local-model server was untouched; yardbot stayed
up. A later solo qwen2.5vl attempt loaded (2.7 GB) but its
generation starved under load average ~22 and was killed after
~6 minutes without output. **Binding operating envelope (also in
SPEC):** never load two vision models concurrently, never load one
while a large text model is resident, check free memory first;
production calls are sequential and fail closed. Ollama also
restarted once (12:16) as the first proof run began — that run
failed closed on all five snapshots (counts untouched), and the
tracker was fixed so a failed snapshot **stays in the inbox** and
retries instead of being consumed.

**Ground truth (verified by eye):** `proof/src/before.jpg` = 5
piles (+ 2 tennis balls as distractors); `after.jpg` = the same
photo with the center-front pile digitally removed = 4;
`clean.jpg` = a different, empty yard = 0.

**Moondream measurements (all of them, as scored):**

| Test | Result | Truth |
|---|---|---|
| Full-frame JSON prompt | count 2, cells malformed | 5 |
| Prose "point at each pile" | "five" — exact | 5 |
| Overlapping strips, JSON | L1 ✓ / C3 (of 4) / R2 ✓ | 1/4/2 |
| Exact-thirds strips, rows ask | coordinate lists, counts 4/4/4 | 1/4/0 |
| Strip protocol v1 (rows as positions), before.jpg | **10 detections** — float-row noise became phantom piles | 5 |
| Strip count fields, before.jpg | L2 / C3 / R2 (sum 7) | L1 / C4 / R0 (sum 5) |
| Prose total, before.jpg (×3 runs) | 5, 5, 5 | 5 |

**Shipped protocol (v2):** prose total is primary; strip count
fields only distribute the total across columns (largest-remainder);
positions are column-level; disagreement ≥ 2 flags the sighting
low-confidence. Full proof run under v2: see the proof section
below.

**Hub instability during the proof campaign (reported as itself):**
the hub's Ollama service crashed/restarted twice mid-proof
(~12:16 and ~13:06 CST), and for a stretch moondream returned
EMPTY completions — including, in proof run 6, inside a verified
clean envelope (no model resident, 8.6 GB free). One confound was
found and fixed along the way: a count-only strip prompt returned
empty completions in runs 4–6 while the original rows-worded prompt
had answered reliably, so the shipped prompt keeps the rows wording
(the parser reads only the count field), and `_ask` retries once on
an empty completion. Other lanes also kept reloading qwen3:8b
(6.7 GB) beside the 1.3 GB vision model, and load average spiked
above 30 at the worst point. Every failed run failed **closed**:
zero state changes, every snapshot retained in the inbox for retry.
The final proof was therefore run per-item through a health gate
(wait for API-up + no resident model, feed one snapshot, verify,
proceed) — the same checkpointing the stills collector got. In
production the daemon polls every 30 s and retries failed snapshots
indefinitely, so this class of outage delays counts; it never
corrupts them.

## Proof (dry, labeled synthetic — staged snapshots, proof home)

Staged sequence in `~/poop-tracker-proof/inbox/` (sidecars:
camera `test`, zone `back_yard`, source `proof-staged`): 001 before
(11:55) → 002 before again (12:05, no-double-count check) → 003
after (12:20, `person_event: true`) → 004 after-confirm (12:35,
pickup should register here, `pickup_confirmations=2`) → 005 clean
(12:50).

**Results (protocol v2, per-item health-gated runs 8–9, every item
completed on try 1 through its gate):**

| # | Snapshot | Truth | Model read (prose / strips) | State outcome |
|---|---|---|---|---|
| 001 | before | 5 | **5** / [2,3,2] → cols L2 C2 R1 | 5 new instances; `new_turds` spooled; marker jumped 0→2, `marker_too_much` spooled **held dark** |
| 002 | before again | 5 | **5** / [2,3,2] | **zero changes — no double-count** ✓ |
| 003 | after (1 pile removed) | 4 | 5 / [2,2,2] | no change — **the model missed the removal** (sticky count) |
| 004 | after-confirm | 4 | 5 / [2,2,2] | no pickup — direct consequence of 003's miss |
| 005 | clean (empty yard) | 0 | 2 / [1,1,1] | **2 phantom piles** in an empty yard; 3 newest-in-column slots accrued miss #1 |
| 006 | clean-confirm (added to complete the pickup chain) | 0 | 2 / [1,1,1] | the 3 accrued slots hit miss #2 → **3 pickups registered** (T-002, T-004, T-005), `pickup` spooled; outstanding 5→2; `marker_all_clear` spooled held dark |

Final proof ledger (`proof/LEDGER-proof.md`): dropped 5, picked up
3, outstanding 2 — the two remaining slots are exactly the model's
sticky "2" on the empty yard. **The ledger faithfully tracks the
model's world, errors included.** What the proof establishes:
counting is exact when the yard has clearly visible piles (001/002);
the state machine, no-double-count rule, two-confirmation pickup
chain, marker crossings, all-clear, spool and relay all work
end-to-end with real model output. What it also establishes,
plainly: this free model does not notice a single-pile removal
against a grass-texture patch, and it hallucinates ~2 piles in an
empty yard photo. On real NVR snapshots (real piles, real removals,
yard backgrounds the camera sees daily) accuracy may differ — it
cannot be claimed better until the credential lands and real events
flow. The relay drain (dry) rendered all four spool records
correctly: `new_turds` to the boys as DRY messages,
`marker_too_much` and `marker_all_clear` HELD-DARK to the two boys
and their mother with the full missed list, and `pickup` to the boys — and
fetched the 006 snapshot successfully (a spool snapshot-path fix —
records now point at `processed/`, where the file actually lives —
was made and verified during the proof).

## Existing-footage scan (addition 1) + stills first pass (additions 2–4)

**There is no real footage.** The hub's Frigate is a Dec 6 pilot:
one `test` camera stream-looping a generated 30-second test-pattern
MP4. The ~18 GB / 5,986 stored segments are that loop re-recorded
(segment sizes alternate between exactly two byte counts; a frame
from a stored segment is byte-identical — same MD5 — to a frame
from the source MP4; the Frigate event count is 0, ever). No turds
to find, no Lucy outings to extract, and none were manufactured.
The real footage lives on the Reolink NVR behind Adny's pending
credential (`~/kindling/.reolink_cred` on the hub, his step).

**Stills defect + fix (defect report 12:32 CST):** the collector's
first cron run printed NONE — unreliably. `extract_frame` baked the
frigate **container's** `/usr/lib/ffmpeg/*/bin/ffmpeg` glob into a
**host** shell command, where it matches nothing; all 25 sampled
extractions failed, AND the watermark advanced past the whole span
anyway. Fixes shipped in `lucy_stills.py`:
1. Extraction is **local** now: segments are fetched one at a time,
   the frame is cut with this VM's ffmpeg resolved via
   `shutil.which("ffmpeg")` (`/usr/bin/ffmpeg` v9.1 fallback) —
   never a hard-coded glob; hash-dedupe happens locally on the
   extracted frame; only unique frames are uploaded for
   classification.
2. Watermark discipline: the watermark advances only over the
   **contiguous fully-processed prefix** of sampled segments
   (extracted + classified, or an exact-hash dupe of one). A failed
   moment stays reachable. (Same gating applied to the NVR path.)
3. The state file's watermark was **reset to null** (its pre-run
   value — the failed run's own notes prove it started unset:
   "5,842 since watermark" of 5,842 total), so the corrected first
   pass covers the full span.

**Corrected first pass — after the ffmpeg fix:** the run reached
classification (extraction worked: 25 sampled, **2 unique after
hash dedupe** — the loop collapsing exactly as predicted), but the
13:35 run's classification died anyway: every chunk came back
"classifier unreachable after 3 attempts (ssh rc=255)" — the hub's
SSH transport itself was dropping for the whole window. So the
classifier leg was rebuilt a second time: it now runs as a
**detached job on the hub**, started and polled by short SSH calls;
a dropped poll loses nothing. Watermark stayed null through both
failed runs (the gating held — no moments lost).

**Test-camera defect (13:57 run, reported by the fleet):** with
transport fixed, the classifier finally answered — and hallucinated
a full tag set (act+evidence+cleanup+outing, dog and person
"present") on a **color-bar test-pattern frame**, spooling
`20261221193742_test_act.jpg`. The cron worker visually verified it
and withheld all sends; the file sits in the outbox as a documented
false positive (not deleted — deletion is Adny's word). Fixes
shipped: (1) the **`test` camera is excluded at the source**
(`--exclude-cameras`, default `test`) — Frigate's only camera is
the pilot loop, so it is treated as no-source, not footage;
(2) a **deterministic test-pattern rejection** screens every
extracted frame before classification (flat-run fraction: pattern
0.663 vs real photos 0.002, threshold 0.35 — verified against the
actual false-positive frame and all three proof photos);
(3) SPEC now states plainly that real stills are NVR-gated.

**Proven pass (14:03 CST, after all fixes):** the collector ran
against the waiting inventory in 1.8 s and printed, verbatim:
"frigate: 5847 segment(s) from excluded camera(s) test ignored —
test/pilot source, not footage" · "no real footage source: Frigate
carries only excluded test camera(s); real stills are NVR-gated
until the Reolink credential lands" · `NONE`, exit 0. That NONE is
now reliable: it means "no real source," said out loud in the
state notes. Idempotence holds (repeat runs re-list and re-filter
at listing cost only; the watermark tracks real-source progress
only and was left exactly where the fleet instruction said to
leave it: `2026-12-21/19/test/37.42.mp4`).

## Notification templates (verbatim — for Adny's approval)

Per-event (to the two boys):

- **new_turds:** "Poop patrol — {new} new pile(s) in the yard, {outstanding} out there now. Can one of you scoop them on your next trip outside? Thanks."
- **pickup:** "Poop patrol — {picked} pile(s) picked up. {outstanding} left out there. Thanks for keeping the yard clean."
- **clean_yard:** "Poop patrol — that's the last of them. The yard is clean. Nice work, thanks."

Markers (to the two boys + their mother; `{missed_list}` lines are
`- {id} — {position} — out for {age}`, oldest first):

- **marker_heads_up (≥3):** "Poop patrol — heads up: {outstanding} piles are outstanding in the yard.\nMissed so far:\n{missed_list}\nCan someone work on these today? Thanks."
- **marker_too_much (≥5):** "Poop patrol — this is too much poo: {outstanding} piles outstanding.\nMissed:\n{missed_list}\nThe yard needs a real cleanup today, please."
- **marker_capacity (≥8):** "DANGER, DANGER — YARD AT CAPACITY: {outstanding} piles outstanding.\nMissed:\n{missed_list}\nFull cleanup needed — everybody scoops today."
- **marker_reminder (≤1/day while over a marker, no improvement):** "Poop patrol — morning check: still {outstanding} piles outstanding, no improvement since the last alert.\nMissed:\n{missed_list}"
- **marker_all_clear (back to 0 outstanding):** "Poop patrol — good job: down to {outstanding} pile(s) outstanding. The yard is back under control. Thanks."

**Proposals for Adny:** marker defaults 3 / 5 / 8 as above; the
all-clear note — proposed YES (implemented; fires only on crossing
back down to level 0, not on intermediate drops).

## GitHub — PREPARED, NOT PUSHED (per Grok rundown #8 correction)

The publish package is fully prepared at
`github-publish/poop-tracker/` in the project dir: the public
README, this SPEC and BUILD report, the production LEDGER, and the
code with deployment identifiers replaced by placeholders
(Messenger thread IDs appear nowhere in the package — verified by
grep; first names only; no credentials, no address, no camera auth
material). **It has NOT been pushed.** Per the correction to
Addition 8, the publish waits until the build has landed AND Adny
says publish. The remote repo's current state was verified by
public read on 2026-12-22: `github.com/DickiePeterson/woodbot`,
branch `main`, HEAD `38712e5311af2cc5952bf82394504bb3bc8d2e35` —
the poop-tracker folder is not there yet, and won't be until
Adny's word. When he gives it, the push is one step from the
prepared package, verified by reading the remote back.

## What lights it up

1. Adny provisions the NVR credential on the hub (his step, R-03) —
   yardbot's real yard events then feed the tracker inbox and the
   stills collector switches to NVR events (`--source nvr` is
   already written).
2. Adny approves the templates above → flip
   `marker_alerts_enabled` to true in the hub config. Until then
   every marker record spools held-dark and the relay prints it for
   Adny only.
