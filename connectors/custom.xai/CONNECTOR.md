# xAI

- `custom.xai` connects Muse to xAI (Grok) through its REST API. It authenticates with the registered `api_key` credential and calls only `api.x.ai`.

- The helper is `~/custom-connectors/custom.xai/bin/xai_call.py`. It lists the models the account can call and sends single-turn chat completions.

## Connect

- The connection was registered with `credentials.request_api_access` and these details. Reuse them to reconnect:

```json
{
  "provider": "xai",
  "auth_scheme": "api_key",
  "placement": "bearer_header",
  "api_hosts": ["api.x.ai"]
}
```

- Before the first change in a conversation, prove access with a harmless read:

```text
python3 ~/custom-connectors/custom.xai/bin/xai_call.py models
```

## Credentials

- The registered connection holds the credential. Helpers import `/opt/muse/skills/custom-connector-setup/bin/dynamic_credentials.py`, which returns an `hsurr:` surrogate and places it where the provider reads the key. Muse swaps in the real credential only on an approved request to a registered host.

- Never put a key, token, password or cookie in this doc, a helper, a command argument, an environment variable or a log. Never ask the user to paste one in chat.

- Keep redirects disabled on authenticated requests.

- On a 401 or 403, check the request first. Confirm that the helper attached the credential, that the host is registered and that the placement and scopes match.

- Only when a request that carried the credential is still rejected, call `credentials.request_api_access` with the details above and `"reconnect": true`.

## List models

- Read the models the account can call. Use it to prove access and to see the exact model ids the account offers.

```text
python3 ~/custom-connectors/custom.xai/bin/xai_call.py models
```

- The command prints one model id per line and reads data only. Verified 2026-12-21 with twelve ids: `grok-4.20-0309-non-reasoning`, `grok-4.20-0309-reasoning`, `grok-4.20-multi-agent-0309`, `grok-4.3`, `grok-4.5`, `grok-4.6`, `grok-4.7`, `grok-imagine-image`, `grok-imagine-image-2.0`, `grok-imagine-video`, `grok-imagine-video-1.5` and `grok-imagine-video-1.5-lite`.

## Chat completion

- Send one user prompt and print the reply. The helper first reads the models list and picks the flagship plain-release grok-4 model from the ids actually returned, then posts to `/v1/chat/completions` with max_tokens 64.

- **Standing system context (stateless-context fix, 2026-12-21):** the API is stateless, so every `chat` call automatically prepends a system message built from Grok's standing briefing pack, `~/grok-lane/BRIEFING.md`. The helper extracts sections 1 (co-coordinator charter), 2 (the six hard lines), 5 (lane roster) and 8 (the T3 hub surface) at call time (~5.5 KB) — the full pack is not sent; per-task material belongs in the user prompt. Editing BRIEFING.md changes what future calls carry. If the pack or a required section is missing, `chat` fails loudly rather than sending a context-free call.

```text
python3 ~/custom-connectors/custom.xai/bin/xai_call.py chat "<prompt>"
```

- The output is the reply text, then the model id the API reports, then the usage object as JSON. Each call spends from the prepaid xAI credit balance the user purchased.

- Verified 2026-12-21 with the prompt "Reply with exactly: GROK LANE LIVE" against `grok-4.7`. The API returned usage with prompt_tokens 1260, completion_tokens 12, total_tokens 1622 and cost_in_usd_ticks 29640000. The model declined to repeat the forced phrase and answered in its own words. Treat reply wording as the model's choice and the returned usage as the proof the call ran.

## Recover from errors

- On a 401 or 403, check the request first. Confirm that the helper attached the surrogate, that the request went over https to `api.x.ai` and that the placement is `bearer_header`.

- The helper refuses redirects and fails with an error if the API redirects. Verify the endpoint instead of following the redirect.

- A chat call that times out may still have completed and spent credit. Check the account usage before sending the same prompt again.

## Limits

- Only the models list and single-turn chat completions are implemented and verified. Chat calls are single API turns, but each carries the standing briefing extract as system context (see Chat completion). Streaming, session-based multi-turn conversations, tool calls and the image and video models are untested through this helper.

- The helper chooses the chat model from the live models list on every call and takes no model override flag.

## Related skills

- Use `muse.skill_search` to find other skills and `muse.connector_search` to find other connectors.
