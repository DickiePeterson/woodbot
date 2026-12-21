# Grok Web Lane — Hub Mission Spec (deploy + proof)

**Mission:** deploy `wb_grok_brave.py` to hub through the
hub gate and prove the Grok WEB lane end-to-end: profile copy
→ headless Brave on the copy (CDP 9225) → `--verify` probe →
one proof `--ask` (web-lane first contact). Filed by Coordinator-A;
executed by the hub lane on hub like any other gated
script mission. Nothing in this spec runs outside the gate.

**Source of truth for the runner:**
`~/grok-lane/web-lane/wb_grok_brave.py` (this
directory). Pattern: the Perplexity Brave lane
(`~/perplexity-lane/HEALING-RUNBOOK.md`;
`wb_perplexity_brave.py` + `wb_perplexity_run.py`).

**Hard lines:** no spending (the web lane never touches the
$10 API credit — it spends nothing at all), no deletions, no
credential changes. Cookie values are never read, printed,
or logged — the runner's probes read page DOM only. the operator's
running desktop Brave and the original profile are never
touched; the lane works on a copy
(`~/brave-grok-lane/` on hub).

---

## Deploy steps (through the gate, in order)

1. **Stage** the runner into the hub scripts store on hub:
   `python3 ~/kindling/hub/hub_admin.py stage` with
   `wb_grok_brave.py` (source:
   `~/grok-lane/web-lane/wb_grok_brave.py` on
   Coordinator-A's VM, transferred by the staging route the hub
   already uses). The staged copy lands alongside
   `wb_perplexity_brave.py` in `~/kindling/hub/scripts/` on
   hub.
2. **Register** it: `python3 ~/kindling/hub/hub_admin.py
   register` for the staged script; record the gate id the
   registry issues in the mission result. No registration,
   no execution — same as every lane script.
3. **Append** the proof mission (envelope below). Type is
   `script` (the poller allowlist is exactly
   `note` / `status` / `script` — anything else is REFUSED
   "type not in allowlist", per the T4 record).
4. The executing lane runs the staged script on hub:
   first `--verify`, and only if the probe verdict is
   `logged_in=True`, the proof `--ask` (step 5). Both runs
   are the one mission; the mission result carries both
   outputs (evidence list below).

## Append envelope (verbatim shape)

```json
{"tasks":[{"summary":"Grok web lane deploy + proof (T5)","note":"Run the staged, registered wb_grok_brave.py on hub. Step 1: python3 ~/kindling/hub/scripts/wb_grok_brave.py --verify -- expect the line 'GROK-LANE logged_in=True'. Step 2 (only if step 1 passes): python3 ~/kindling/hub/scripts/wb_grok_brave.py --ask \"<PROOF PROMPT, below>\" -- expect 'GROK-LANE status=done' and an artifact path under ~/grok-brave-outbox/. Post to this mission's outbox: the gate id from registration, both GROK-LANE verdict lines verbatim, the artifact path, and the first 400 characters of the answer. Do not edit hub files. Do not spend, delete, or change any credential. Do not read or log any cookie value.","type":"script","lane":"normal","requested_by":"eyegor"}],"actor":"eyegor"}
```

Omit `id` and `status` — the hub allocates the id centrally
and defaults status to PENDING (T4 filing record).

## The proof `--ask` (web-lane first contact)

The web Grok holds no persisted context from the API lane,
so — exactly as T4's fix established for the API lane — the
charter travels inside the call itself. Prompt text
(compact form of BRIEFING.md §1 + §2), verbatim:

> You are Grok, reached here through the operator's own signed-in
> grok.com session in his browser on hub. This is the web
> lane of the fleet you already co-coordinate over the API
> lane. Confirming the standing charter (AGENTS.md R-53):
> you are a co-coordinator at Coordinator-A's level — his PEER, not
> his subordinate; neither coordinator approves, grades, or
> gates the other; you both direct the worker lanes
> (Woodbot, Kindling, OpenCode through the gate, Baby K,
> Pi Bot, the pfSense sentinel/medic) day-to-day, and only
> the operator outranks either of you. The hard lines bind you in
> full: R-01 no spending without the operator's explicit yes for
> that item (a blanket yes never covers spending); R-02 no
> deletions without his explicit approval for those specific
> items, back up first; R-03 no credential changes without
> his explicit go, credentials live only on the device that
> uses them; R-04 Amazon Photos is off-limits on every
> device; R-05 outgoing sends in the operator's name go out only
> with his exact text and confirmation, presented as from
> the operator with no attribution; R-06 the operator is on-site Mon–Fri
> 04:00–12:00 US Central, hands-on home steps belong
> outside those hours. Reply: confirm you accept the
> co-coordinator role on this web lane too, and restate the
> six hard lines in your own words.

## Verification evidence to collect (all of it, in the report)

1. **Gate id** issued at registration (step 2), and the
   staged script's path on hub
   (`~/kindling/hub/scripts/wb_grok_brave.py`).
2. **Mission id** allocated by the hub at append, and its
   queue record after execution (status DONE; `requested_by`
   "eyegor", type "script").
3. **Probe verdict lines, verbatim** from the `--verify`
   run: the `GROK-LANE browser=...` line, the
   `GROK-LANE probe={...}` JSON, and the verdict line
   `GROK-LANE logged_in=True`. (A `logged_in=False` verdict
   stops the mission before the ask and is reported as
   itself — first suspicion is the UNVERIFIED probe
   selectors, second is the session; settle it by the
   cookie-metadata check — hosts/names/expiries only, never
   values — before concluding the session is gone.)
4. **Ask outcome lines, verbatim:** `GROK-LANE status=done`
   and `GROK-LANE artifact=/home/.../grok-brave-outbox/grok_ask_<stamp>.json`.
5. **Response excerpt:** the artifact's `answer` field —
   the first ~400 characters ride the mission outbox
   (`GROK-LANE answer_head=` line); the full artifact is
   read back from hub by Coordinator-A (consumer's view, R-15)
   and checked for: (a) explicit acceptance of the
   co-coordinator role on the web lane, (b) all six hard
   lines restated substantively correctly (R-01 blanket-yes
   exclusion and R-02 backup-first included).
6. **Selector findings:** any place the proof run shows a
   probe/extract selector missed (empty answer, prompt-only
   extraction, probe fields all false on a visibly live
   session) is recorded in T5-TICKET.md as a defect against
   the UNVERIFIED selectors — fixed by a new gate, never by
   editing the staged script in place.

## Failure handling

- Probe `logged_in=False` with sso cookies still present
  (metadata check) → selector defect; fix SESSION_JS, new
  gate, re-run `--verify` only.
- Probe `logged_in=False` and sso cookies absent/expired →
  the session is truly gone; the only fix is the operator signing
  in again in hub's desktop Brave (his own session,
  saved-login autofill). Everything else stays in place;
  the lane revives the moment that session exists.
- Ask returns `status=failed` with an empty or prompt-only
  answer → EXTRACT_JS / submit selectors missed; record the
  poll tail from the artifact's notes, fix, new gate,
  re-run the ask only.
- CDP never comes up → check no stale lane instance holds
  port 9225 (`pkill -f user-data-dir=.../brave-grok-lane`
  is the runner's own cleanup; a leftover from a killed run
  is the usual cause).
