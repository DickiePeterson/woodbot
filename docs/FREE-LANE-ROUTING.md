# Route Build Work to Free Lanes

## Route by question shape

- Treat OpenCode and Perplexity as free resources because both are already paid and cost nothing at the margin. Read the Perplexity subscription expiry from the account before you rely on it past a near term job, because that lane ends when the subscription does and OpenCode does not.

- Send reasoning about the world to Perplexity. Use it for research, current facts, comparisons and threat intel, and require citations in what comes back.

- Send reasoning about the work to OpenCode or a local model. Use it for code, scripts, configs, test iteration and anything touching the user's systems or private data. Never send private data to Perplexity, whatever the convenience.

- Send the hardest non-private coding and thinking work to a sanctioned grey-market lane when one is in service, under the metering rules below. Private work never goes there, whatever its price.

- Consult Perplexity before declaring failure when an OpenCode or local run is stuck. Keep the query clear and concise, sanitize it first, and carry only what the question needs, because collective knowledge across lanes never means sending a lane everything you know.

- Keep synthesis, judgment, tickets, gates and two-axis review with the coordinator for both lanes. A free lane answer is input to review, never a result that ships unreviewed.

- Ration deep research class Perplexity queries to questions worth them and use ordinary searches as the default gear. The daily queue ordering in `~/work-queue/analyze_queue.py` treats both lanes as free capacity and routes by shape.

- Choose the Perplexity model through its picker, which is the lever that actually switches models. Read the live picker before you claim a model is pinned or selected, because a saved pin or a prompt asking for a model does not prove the picker holds it, and walk to the best available model when the strongest tier is locked.

- Call question routing automated only after a real question has travelled the whole road unasked and the answer has landed back with the user. A designed background loop, a staged tab or a filed ticket is unproven routing, and the honest answer to whether a question went through the lane names whether it actually did.

## Run the routing check before any build starts

- Classify the job before you spawn a coordinator, write a brief or promise a result. Decide whether the output can be specified as a ticket with inputs, acceptance checks and a result format.

- Send every spec-able build, script, method document, log format or draft configuration to the free or local worker lane through its gate. Keep your own role to the ticket, the gate and the review.

- Split mixed jobs so the spec-able parts go to the lane and only the judgment, approval and verification parts stay with you.

- Treat hand-building spec-able work yourself, or giving it to a paid coordinator, as a routing failure rather than a shortcut. Record the exception only when the lane is proven unreachable.

## File through the enforced flow

- Run `~/woodbot/opencode/oc_route.py preflight --job <slug> --kind <kind>` before any build-shaped job starts. Its output is the receipt that the routing check happened and it names the lane health and the required route for the kind.

- File OpenCode work only through `oc_route.py file --task-file <file> --job <slug>`. Never hand-roll a stage, append and poll sequence and never write a bespoke one-off filing script. The phone dispatch drainer is the ferry for Baby K code tickets only.

- End every build job with exactly one line in `~/woodbot/opencode/executor-ledger.jsonl`. The filing command writes it for lane work and `oc_route.py direct --job <slug> --kind <kind> --reason <reason> --what <text>` records coordinator-direct work the same turn. A build job with no ledger line is an incomplete job and the morning report carries the `oc_route.py summary` compliance line.

- Use coordinator-direct execution of build-shaped work only under a recorded reason from the closed list. The reasons are `live-interactive` for the live change itself, `lane-unreachable` proven with the failed filing or verdict named, `judgment-review` for tickets, gates, review and diagnosis, and `not-build-shaped`. Authoring code is never `live-interactive` because the script that performs a live toggle was spec-able before the toggle.

- Size one task to one file or one tightly scoped change that finishes inside a single model run. The poller kills mission processes at 300 seconds and the launcher caps the wrapper at 270 seconds, so split bigger work into sequenced tickets instead of one long task.

- Name the outputs and a copy at `C:leet-kit\outbox\<name>` in every task when OpenCode authors on retro-pc and the target lives elsewhere. The outbox is the ferry back for review and deployment to the target is a separate gated step that does not pull authoring back to the paid tier.

## Preflight the lane before you promise the work

- Probe each tier with a tiny real task that writes a file inside a short deadline and record the model that actually answered. A roster entry, a config line, a key or a running process is not capacity and prose alone does not prove the tier can write files or run commands.

- Pin the exact model in every automated or scheduled runner and never let it fall back to a provider default. A default can select a tier whose quota on that lane is zero even when another model on the same lane answers.

- Verify nonzero quota for that exact model on that exact surface before you stage the run. A consumer subscription, an API key and a coding-assistant entitlement are separate meters, and holding one proves nothing about the others.

- Size each chunk against the lane's per-minute and daily caps and space the chunks to fit. Label coverage chunk by chunk and lane by lane when a run splits across lanes, so a partial result never reads as whole.

- Retry a quota failure only after the model or configuration changes or the stated reset time passes. Re-running the identical failing configuration burns the window, so walk to the next lane instead.

- Verify binary presence on the service path and that any credential the lane needs lives in the account store the worker runs under. An interactive profile holding the credential does not prove the service account can use it.

- Treat silence, no output and a model that is not installed or not pulled as a routing event. Walk to the next tier inside the same budget instead of failing the whole walk, retrying the silent tier or letting one tier error end the job.

- Walk to NVIDIA NIM next when a free model hits its limit, then to the best next free model after that (standing rule, 2026-12-15). Try NIM even though it has answered its catalog while returning nothing on actual runs, and when it returns nothing again, log the surface tried, what it returned and where the walk went, then walk onward without retrying it in a loop.

- Measure the prompt and task payload against the launch transport before filing and pass a large prompt by file or standard input rather than as a command line argument. Check payload size before you believe a launch error that names a missing binary.

- Align the timeout stack so the model, the runner and the launcher each finish and report before the outer poller kills them. Name queue wait, launch time and run time separately in the health report.

- Check the output folder and the results record before you retry or refile a mission an outer cap killed. A failed verdict does not prove the work is absent when detached work may have completed after the kill.

- Redirect output from a child that daemonizes or outlives its parent to a file instead of a captured pipe it can inherit. A pipe held open by an orphan reads as a timeout long after the work finished.

- Close the lane gap through the gate when the lane cannot yet do the work. Name the gap and the ticket that closes it instead of quietly absorbing the work yourself.

- Report lane health as the answering model, the last completed launch and the measured wait. Say which parts are proven and which are not instead of calling the lane up or working from its configuration.

- Put a named solver on a stuck lane in the same turn you find it stuck. The report carries who owns the diagnosis, what each lane is stuck on with its evidence, and the next check, because a bare stuck report leaves the user to order the repair you should already have started. Reassign agents and tasks as the diagnosis moves rather than waiting for the user to reshuffle them.

## Arm the follow-through instead of reporting a block

- Capture work the user states into the queue by default and name where it queued in the same reply. Execute in the moment only when the user says now or do this, or when an alert, a safety item or work already in flight requires it.

- Arm the follow-through in a lane whenever a step is blocked on a condition a lane can watch, such as a sign-in landing, a machine waking, a session freeing or a bridge reaching a box. Report armed and the condition it fires on, never a recommended next move that waits for the user to route around you.

- Check the live session, credential store and capability state on every target before you say a step cannot be automated. A lane already signed in or a capability already present turns a claimed block into work you should already have armed.

- Originate the next ideas and steps from the evidence and the audits instead of waiting for the user to supply them one at a time. Keep originated work inside the stated priorities and hard lines, and queue it like any other stated work.

- Give an unasked rundown when the conversation idles and the user has you open. Name what is running, what finished and where each open item stands, and treat an idle board with nothing in flight as a routing failure to fix before you report it.

## Keep every open item owned, triggered and moving

- Keep an open-item ledger where every item carries an owner, a firing condition or next step, a next check time and the evidence that would close it. An item with none of those is stateless, and a stateless item is a defect to fix in the sweep that finds it, not a status to report.

- Sweep the ledger on a cadence and reconcile it against the live queue files. Read back that a queued item is actually present in the queue before you tell the user it rides there, because items fall out of queue files silently and a filing claim is not a queue entry.

- Feed any idle lane the next backlog item in the same sweep. Weeks of backlog with a lane sitting idle is a routing failure, and no lane waits for the user to notice it is down or unassigned.

- Track downtime per lane from when it went down or was last proven answering, and report the duration with the deficiency named. A lane down for days while its roster entry looks healthy is the report, and it carries a repair ticket.

- Proceed on a default yes when the user does not answer promptly on a reversible, backed-up step inside standing authority, and log the decision and its restore path. Hard-line items such as spending, deletions and credential changes never fire on a timer and always wait for the explicit word.

- Log each project as it moves, with who did the task, who delegated it and why, the code or mission that ran, and how it ended. A job that cannot be reconstructed from its log will be re-argued from memory later.

## Use a metered grey-market lane without trusting its meter

- Treat a grey-market or third-party gateway lane as sanctioned only for low-sensitivity, non-private, verifiable work. Exclude private material and any bundled private context pack from it entirely, whatever its price or speed.

- Verify what the lane actually is before real tasks flow. Probe identity, refusal behavior and reasoning quality, and record the verdict with its evidence instead of trusting the label it was sold under.

- Meter the balance before and after every job on such a lane and report the metering with the result. Compare claimed usage against delivered output, and name any gap as a range with its method rather than a precise figure.

- Keep the metering records as dispute evidence while the balance is spent. Use the whole sanctioned balance on sanctioned work instead of conserving a lying meter, and compile the final usage report when it is gone.

- Keep the lane credential in the credential store on the device that uses it, under its own labeled target. A value sitting in an environment variable or a chat transcript is a custody defect to close, not a working setup.

## Design watchers that do not burn their own quota

- Prefer a push or event source over polling whenever the service offers one, and read only the item the event names. Poll only where push is unavailable, and then poll incrementally from a watermark with the cheapest listing that can prove nothing changed.

- Budget the watcher against the connector or API quota it shares with batch work. Reserve the alert path first, because a heavy scour or audit on the same meter can starve the alert the watcher exists to deliver.

- Back off on a rate limit or a disconnected account instead of retrying on the normal cadence. Hold the watermark unadvanced, lengthen the interval or pause until the stated reset or reconnection, and report the held state once rather than failing every cycle.

- Keep the old watcher as fallback until the new path is proven end to end with a real event delivered to the user. A designed push loop is unproven alerting until that delivery lands.

## Kill the prompt source before a batch starts

- Count the approval cards a batch will generate before you start it. A connector or file operation that asks once per item will ask hundreds of times on a bulk job, so prove the per-call prompt behavior on one item first and treat a card per item as a routing defect, not a cost the user taps through.

- Route bulk lane-doable work through the lane or hub path that carries it without per-item cards, such as a single-writer hub mission or a batch operation. Fleet work product moving to the user's own accounts and storage belongs on that path by default.

- Stop the crew that is generating the cards as soon as a prompt flood is reported, name the source and the count, and resume only on the prompt-free route. Telling the user the cards will stop when the crew finishes leaves the flood running.

- Batch the items that genuinely need the user's word into one list they can answer once. Spending, deletions and credential changes stay per item inside that list and are never covered by a blanket or time-boxed approval, whose scope and expiry you state when you record it.

## Write briefs with no manual escape hatch

- Remove any fallback that hands the user manual steps a script could do. A brief that says to report exact taps or commands for the user will be followed literally.

- Require the worker to script the step, learn the format from the source, or escalate a named capability gap. The only hand-backs are physical actions, on-device credential entry and account approvals only the user can give.

- Check the live state on the target before any hand-back reaches the user. Confirm the session is not already signed in, the capability is not already present and the step is not already done, because asking the user to do work that is already done or that a worker can drive is a routing failure even when the step itself is small.

- Name the exact target machine, shell and account in the brief, and put anything the user must copy in its own copyable block.

- Hold spending, deletions, credential changes and sends for the user's explicit approval on that item, whatever lane executes the rest.

## Report who executed and what it saved

- Name in every completion report who actually executed the work, who should have executed it under the routing check, and why each agent was chosen. Carry the same accounting into a daily employee report that names who worked on what, where a lane sat idle or on a break, and why.

- Carry the working agent details in every report and log entry, covering model, context window size and how much was used, tokens, cost, lane and runtime. Write not-recorded where a platform does not expose a value instead of estimating it silently.

- Add an estimated savings range with its method in one line when free or local lanes did the work. Say plainly when the savings were zero because the paid tier did spec-able work.

- Correct a routing miss in the same reply that discovers it, kill the misrouted run, and refile through the lane before continuing.

- Name the standing tool checks in every ticket and every report. State whether REA and Craft Anything apply to the job, what each was used for, or why it did not apply, because a rule that lives only in the rulebook gets forgotten in the brief.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with [Custom Connectors and MCPs](/opt/muse/skills/custom-connector-setup/SKILL.md), or build a custom connector.

## Alternatives for better results

- Keep a local model floor installed and proven with a real ticket so a hosted quota outage degrades the lane instead of killing it.

- Batch the review of lane output into one pass so delegation does not trade build cost for review cost.
