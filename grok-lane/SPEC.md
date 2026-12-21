# Grok Lane — Coordinator Connection Spec

Granted: the operator, 2026-12-21 07:35 CST — "Coordinator — Grok directs
the fleet day-to-day, like I do." Recorded as AGENTS.md R-53.

## What Grok gets
- Coordinator-level authority at Coordinator-A's level (Part 2A level 3):
  directs the worker lanes day-to-day (Woodbot, Kindling, OpenCode
  through the gate, Baby K, Pi Bot, sentinel/medic).
- Hard lines bind in full (R-01/R-02/R-03/R-04): no spending, no
  deletions, no credential changes — those queue for the operator's word,
  whoever is coordinating.
- Coordinator conflicts settle by the operator's word (collision ladder).

## What does NOT exist yet
- No fleet route to Grok. The Grok app (installed on operator-phone
  2026-12-21 via Play, operator account) is a chat app only; it
  cannot reach the hub, the queue, or any lane.
- No xAI connector exists in the catalog (searched 2026-12-21).

## Build (staged, not started)
1. xAI developer account at console.x.ai — DONE 2026-12-21:
   the account already existed ("operator team account"); signed in with
   Google ([operator email redacted]), no new account, no
   password step. Billing lives at grok.com/dashboard/billing:
   plan Free, credit balance $0.00, no payment methods on file.
2. API credit purchase — DONE 2026-12-21 ~09:53: the operator approved
   $10 ("Ok, $10 credit, set me up and explain") and completed
   the purchase himself while holding the billing screen.
   VERIFIED 2026-12-21 09:54: billing page reads "Purchased
   credits: $10.00," paid invoice dated Dec 21, 2026 for $10.00,
   plan still Free, $0.00 used this month.
3. API key custody per R-03 — REVISED 2026-12-21: the operator ordered
   the key created from his phone (superseding the hub
   browser-session plan in TICKETS.md T1 / hub mission
   2026-12-21-2572, which the hub REFUSED at filing and never
   executed). The phone-created key is held in Muse's Secure
   Vault for the custom.xai connector, and the connector runs
   from Coordinator-A's VM like custom.anthropic. The key value never
   appears in chat/Drive/logs/memory. Step 4's hub surface
   (T3) is unchanged in intent: Grok still reads queue state,
   files missions, and reads results through the hub hub's
   existing gate/registry.
4. Custom connector via the custom_connector_setup skill:
   `custom.xai` connector doc + helper, modeled on
   custom.anthropic. Lane surface: hub mission intake on hub —
   Grok reads queue state, files missions, reads results; every
   write passes the existing gate/registry like any lane traffic.
5. Proof before reliance: one end-to-end mission directed by Grok
   (queue → Woodbot executes → result verified from the consumer's
   view, R-15), reported to the operator, before day-to-day directing
   starts. **STATUS 2026-12-21: T4 PASSED on re-run — day-to-day
   directing over this lane is LIVE.** First run failed as a
   connection defect: the connector's chat calls were stateless
   and carried no charter/briefing context, so the model held
   none of the context first contact had supplied in-call, and
   declined to compose the payload. Fix built the same day:
   `xai_call.py` prepends a system message to every chat call,
   extracted at call time from BRIEFING.md sections 1/2/5/8
   (charter, hard lines, lane roster, hub surface), failing
   loudly if the pack is missing. Re-run: Grok composed the
   append envelope in one pass; mission **2026-12-21-2574**
   (type "status", requested_by "grok") was filed verbatim,
   executed by the lane (DONE, wait 47s, result "state.json
   regenerated"), and verified against Coordinator-A's own fresh hub
   pull — counts reconcile exactly. Re-run cost ≈ $0.0202 of
   the purchased credit. Full record: TICKETS.md T4.

## R-52 assessment
- REA: does not apply — no foreign software to inspect; the xAI
  API is a documented public interface.
- Craft Anything: does not apply — standard connector build from
  the existing custom.anthropic pattern, no clean-room rebuild.

## Open decision (the operator's)
- Funding is settled (step 2, done 2026-12-21), and the T4
  connection fix is built and proven (step 5). No open
  decisions remain on this spec; the lane is live for
  day-to-day directing inside the hard lines.
