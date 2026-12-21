#!/usr/bin/env python3
"""xAI (Grok) API helper for the custom.xai connector.

Usage:
  python3 xai_call.py models
  python3 xai_call.py chat "<prompt>" [--max-tokens N]

The API key comes from the registered Secure Vault connection
`custom.xai` via dynamic_credentials; it is never in this file,
in arguments, or in output. Redirects are refused on every request.

Standing context (stateless-context fix, 2026-12-21): every
`chat` call prepends a system message built from Grok's standing
briefing pack, ~/grok-lane/BRIEFING.md, so each fresh
model instance holds the coordinator charter. Choice recorded
here per the fix ticket: a compact extract, not the full pack —
sections 1 (charter: peer co-coordinator, the operator sole principal),
2 (the six hard lines), 5 (lane roster) and 8 (the T3 hub
surface) are extracted at call time (~5.3 KB, ~1.3k tokens);
the routing/reporting/live-state sections are deliberately
left out of every call (they change per task and belong in the
user prompt when relevant). Extracting from BRIEFING.md at
call time keeps one source of truth: when the pack is
refreshed, the system context follows. If the pack or a
required section is missing, chat fails loudly instead of
sending a context-free call — a coordinator call without the
charter is the defect this fixes.
"""

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

BASE = "https://api.x.ai"
CONNECTION = "custom.xai"
ALLOWED_HOSTS = ["api.x.ai"]

BRIEFING_PATH = Path.home() / "workspace" / "grok-lane" / "BRIEFING.md"
# Section numbers (BRIEFING.md "## N." headings) that make up the
# standing system context: 1 charter, 2 hard lines, 5 lane
# roster, 8 hub surface. See the module docstring for the choice.
BRIEFING_SECTIONS = ("1", "2", "5", "8")


def load_system_context():
    """Extract the standing charter sections from BRIEFING.md."""
    try:
        text = BRIEFING_PATH.read_text(encoding="utf-8")
    except OSError as exc:
        raise SystemExit(f"briefing pack unreadable ({BRIEFING_PATH}): {exc}")
    parts = re.split(r"(?m)^(## .*)$", text)
    sections = {}
    for i in range(1, len(parts) - 1, 2):
        match = re.match(r"## (\d+)\.", parts[i])
        if match:
            sections[match.group(1)] = parts[i] + parts[i + 1]
    missing = [n for n in BRIEFING_SECTIONS if n not in sections]
    if missing:
        raise SystemExit(
            f"briefing pack {BRIEFING_PATH} is missing section(s): "
            + ", ".join(missing)
        )
    extract = "\n".join(sections[n].rstrip() for n in BRIEFING_SECTIONS)
    return (
        "You are Grok, fleet co-coordinator, reached through the "
        "custom.xai connector. The following is your standing "
        "briefing pack (extract of ~/grok-lane/BRIEFING.md, "
        "issued by Coordinator-A under the operator's R-53 grant). It is in force "
        "for this call.\n\n" + extract
    )


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def _open(request):
    add_surrogate_to_request(request, CONNECTION, allowed_hosts=ALLOWED_HOSTS)
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=60) as response:
            return read_json_response(response)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        print(f"HTTP {exc.code} from {request.full_url}: {body}", file=sys.stderr)
        raise SystemExit(1)


def list_models():
    request = urllib.request.Request(f"{BASE}/v1/models", method="GET")
    payload = _open(request)
    return [entry["id"] for entry in payload.get("data", []) if "id" in entry]


def pick_chat_model(model_ids):
    """Flagship non-beta grok-4-class chat model actually returned by the API."""
    def usable(mid):
        low = mid.lower()
        return "beta" not in low and "vision" not in low and "code" not in low

    grok4 = [m for m in model_ids if m.lower().startswith("grok-4") and usable(m)]
    plain = [m for m in grok4 if re.fullmatch(r"grok-4\.\d+", m.lower())]
    if plain:
        # Plain release line (grok-4.3, grok-4.5, ...): highest version is
        # the flagship; dated/variant ids are snapshots.
        return max(plain, key=lambda m: float(m.split(".")[-1]))
    if grok4:
        return sorted(grok4, key=len)[0]
    grok = [m for m in model_ids if m.lower().startswith("grok") and usable(m)]
    if grok:
        return sorted(grok, key=len)[0]
    raise SystemExit("no usable grok chat model in the models list")


def cmd_models():
    for mid in list_models():
        print(mid)


def cmd_chat(prompt, max_tokens=64):
    model = pick_chat_model(list_models())
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": load_system_context()},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": max_tokens,
    }).encode("utf-8")
    request = urllib.request.Request(
        f"{BASE}/v1/chat/completions",
        data=body,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    payload = _open(request)
    choices = payload.get("choices", [])
    text = choices[0]["message"]["content"] if choices else ""
    print(text)
    print("model:", payload.get("model", model))
    print("usage:", json.dumps(payload.get("usage", {})))


def main(argv):
    if len(argv) >= 2 and argv[1] == "models":
        cmd_models()
        return 0
    if len(argv) >= 3 and argv[1] == "chat":
        max_tokens = 64
        rest = argv[3:]
        if rest:
            if len(rest) == 2 and rest[0] == "--max-tokens" and rest[1].isdigit():
                max_tokens = int(rest[1])
            else:
                print(__doc__.strip(), file=sys.stderr)
                return 2
        cmd_chat(argv[2], max_tokens)
        return 0
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
