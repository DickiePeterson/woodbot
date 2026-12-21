#!/usr/bin/env python3
"""wb_grok_brave.py -- Grok WEB lane runner, hub-Brave route.

WHY THIS EXISTS (2026-12-21): the operator is logged into Grok
(grok.com) in hub's desktop Brave (snap profile; session
verified live 2026-12-21 -- sso / sso-rw cookies present on
.grok.com / .x.ai, exp 2027-06-19, METADATA ONLY: cookie
values were never read, printed, or logged anywhere). The
xAI API lane (custom.xai, BRIEFING.md / TICKETS.md T1-T4) is
the coordinator lane; this runner is the WEB lane -- the
same Grok, reached through his own signed-in browser
session, modeled directly on the Perplexity Brave lane
(~/perplexity-lane/HEALING-RUNBOOK.md):

  1. Refresh a COPY of the Brave profile (Local State +
     Default, caches excluded) into ~/brave-grok-lane/ --
     the original profile and the operator's running desktop Brave
     are never touched, locked, or closed. The copy decrypts
     its own cookies on the same machine/user (proven by the
     Perplexity lane, 2026-12-20). Re-copying IS the refresh.
  2. Launch headless Brave on the copy with CDP 9225
     (Perplexity lane owns 9224; wb_perplexity_run's retro-pc
     Chrome used 9223 -- no collision).
  3. Probe before ask: the runner's own SESSION_JS must read
     logged_in=True or an --ask reports BLOCKED_SESSION.
  4. Ask: open grok.com chat, insert the prompt, submit,
     poll for response stability, extract the response text,
     write a JSON artifact to ~/grok-brave-outbox/ and print
     a one-line summary.

PROVENANCE: the websocket client, the CDP class, open_session
and navigate are copied from wb_perplexity_run.py (the lane
machinery the Perplexity Brave runner imports unchanged);
the profile-copy / launch / desktop-env shell follows
wb_perplexity_brave.py. The Grok-specific page probes
(SESSION_JS / ANSWER_POLL_JS / EXTRACT_JS) and the ask flow
are modeled on run_ask in wb_perplexity_run.py but are NEW
for grok.com's DOM -- every selector in them is a best
estimate, UNVERIFIED until the T5 proof run (see
MISSION-SPEC.md) exercises them against the live site.
Differences from the Perplexity lane, deliberate:
  - No citation gate. Perplexity's SPEC 2.4 makes an uncited
    answer a FAILED proof; Grok web answers carry no such
    requirement -- status "done" = a non-empty extracted
    response that is not just the prompt echoed back.
  - --verify exits 1 when logged_in is not True, so a hub
    mission can gate on the probe verdict mechanically.

Usage:
  wb_grok_brave.py --verify
  wb_grok_brave.py --ask "question text"

Read-only toward the account beyond the ask itself: no
settings pages, no clicks outside the ask flow, no
credential handling of any kind (R-03). The session cookie
is used by the browser itself, in place, on this machine.
Cookie values are never read, printed, or logged anywhere
in this runner -- the probes look at page DOM only.

Hard lines: no spending (the web lane never touches the
$10 API credit), no deletions, no credential changes
(R-01/R-02/R-03 bind in full).
"""
import base64
import hashlib
import json
import os
import re
import socket
import struct
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
SRC = HOME / "snap/brave/current/.config/BraveSoftware/Brave-Browser"
DST = HOME / "brave-grok-lane"
OUTBOX = HOME / "grok-brave-outbox"
BRAVE = "/snap/bin/brave"
PORT = 9225
GROK_URL = "https://grok.com/"


def out(msg):
    print(msg, flush=True)


# ----------------------------------------------------------------
# Minimal RFC 6455 websocket client (stdlib only).
# Copied from wb_perplexity_run.py (lane machinery, unchanged).
# Client frames are masked per spec; server frames are not.
# Handles fragmentation, ping/pong, and the 126/127 length forms.
# ----------------------------------------------------------------

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def ws_connect(ws_url, timeout=15):
    """Open a websocket to a ws:// URL; returns a socket set up
    for ws_send / WSReceiver. Raises OSError on any failure."""
    m = re.match(r"ws://([^/:]+):(\d+)(/.*)?$", ws_url)
    if not m:
        raise OSError("unsupported ws url: %s" % ws_url)
    host, port = m.group(1), int(m.group(2))
    path = m.group(3) or "/"
    sock = socket.create_connection((host, port), timeout=timeout)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    req = ("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\n"
           "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\n"
           "Sec-WebSocket-Version: 13\r\n\r\n"
           % (path, host, port, key))
    sock.sendall(req.encode("ascii"))
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = sock.recv(4096)
        if not chunk:
            raise OSError("ws handshake: connection closed")
        buf += chunk
    head, _, rest = buf.partition(b"\r\n\r\n")
    if b" 101 " not in head.split(b"\r\n", 1)[0] + b" ":
        raise OSError("ws handshake refused: %s"
                      % head.split(b"\r\n", 1)[0][:120])
    expect = base64.b64encode(
        hashlib.sha1((key + WS_GUID).encode("ascii")).digest())
    if expect not in head:
        raise OSError("ws handshake: bad Sec-WebSocket-Accept")
    return sock, rest


def ws_encode_frame(payload, opcode=1):
    """One masked client frame carrying `payload` (bytes)."""
    mask = os.urandom(4)
    n = len(payload)
    if n < 126:
        hdr = struct.pack("!BB", 0x80 | opcode, 0x80 | n)
    elif n < 65536:
        hdr = struct.pack("!BBH", 0x80 | opcode, 0x80 | 126, n)
    else:
        hdr = struct.pack("!BBQ", 0x80 | opcode, 0x80 | 127, n)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return hdr + mask + masked


def ws_send(sock, text):
    sock.sendall(ws_encode_frame(text.encode("utf-8"), opcode=1))


class WSReceiver:
    """Streaming frame parser over a socket; recv_message()
    returns one complete text message (str), answering pings
    and reassembling fragments as they arrive."""

    def __init__(self, sock, initial=b""):
        self.sock = sock
        self.buf = bytearray(initial)

    def _fill(self, need):
        while len(self.buf) < need:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise OSError("ws: connection closed by peer")
            self.buf.extend(chunk)

    def _read_frame(self):
        self._fill(2)
        b1, b2 = self.buf[0], self.buf[1]
        fin = bool(b1 & 0x80)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        ln = b2 & 0x7F
        pos = 2
        if ln == 126:
            self._fill(pos + 2)
            ln = struct.unpack("!H", bytes(self.buf[pos:pos + 2]))[0]
            pos += 2
        elif ln == 127:
            self._fill(pos + 8)
            ln = struct.unpack("!Q", bytes(self.buf[pos:pos + 8]))[0]
            pos += 8
        mask = b""
        if masked:
            self._fill(pos + 4)
            mask = bytes(self.buf[pos:pos + 4])
            pos += 4
        self._fill(pos + ln)
        payload = bytes(self.buf[pos:pos + ln])
        del self.buf[:pos + ln]
        if masked:
            payload = bytes(b ^ mask[i % 4]
                            for i, b in enumerate(payload))
        return fin, opcode, payload

    def recv_message(self):
        parts = []
        while True:
            fin, opcode, payload = self._read_frame()
            if opcode == 9:  # ping -> pong, keep waiting
                self.sock.sendall(ws_encode_frame(payload, opcode=10))
                continue
            if opcode == 8:
                raise OSError("ws: close frame from peer")
            if opcode in (1, 2, 0):
                parts.append(payload)
                if fin:
                    return b"".join(parts).decode("utf-8", "replace")
            # other control frames: ignore


# ----------------------------------------------------------------
# CDP client: request/response by id over the websocket.
# Copied from wb_perplexity_run.py (unchanged).
# ----------------------------------------------------------------

class CDP:
    def __init__(self, ws_url, timeout=20):
        self.sock, rest = ws_connect(ws_url, timeout=timeout)
        self.rx = WSReceiver(self.sock, rest)
        self.sock.settimeout(timeout)
        self.next_id = 0
        self.events = []

    def call(self, method, params=None, session_id=None,
             timeout=30):
        self.next_id += 1
        mid = self.next_id
        msg = {"id": mid, "method": method,
               "params": params or {}}
        if session_id:
            msg["sessionId"] = session_id
        ws_send(self.sock, json.dumps(msg))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            raw = self.rx.recv_message()
            try:
                obj = json.loads(raw)
            except ValueError:
                continue
            if obj.get("id") == mid:
                if "error" in obj:
                    raise RuntimeError("CDP %s error: %s"
                                       % (method, obj["error"]))
                return obj.get("result") or {}
            self.events.append(obj)
        raise TimeoutError("CDP %s: no response in %ss"
                           % (method, timeout))

    def evaluate(self, session_id, expression, timeout=30):
        res = self.call("Runtime.evaluate",
                        {"expression": expression,
                         "returnByValue": True, "awaitPromise": True},
                        session_id=session_id, timeout=timeout)
        result = res.get("result") or {}
        if res.get("exceptionDetails"):
            raise RuntimeError("JS exception: %s"
                               % str(res["exceptionDetails"])[:300])
        return result.get("value")

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def open_session(cdp):
    """Create + attach a target; returns (target_id, session_id).
    Copied from wb_perplexity_run.py (unchanged)."""
    tgt = cdp.call("Target.createTarget", {"url": "about:blank"})
    target_id = tgt.get("targetId")
    att = cdp.call("Target.attachToTarget",
                   {"targetId": target_id, "flatten": True})
    session_id = att.get("sessionId")
    cdp.call("Page.enable", session_id=session_id)
    cdp.call("Runtime.enable", session_id=session_id)
    return target_id, session_id


def navigate(cdp, session_id, url, wait_s=25):
    """Copied from wb_perplexity_run.py (unchanged)."""
    cdp.call("Page.navigate", {"url": url}, session_id=session_id)
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        try:
            state = cdp.evaluate(
                session_id, "document.readyState", timeout=10)
        except Exception:
            state = None
        if state in ("complete", "interactive"):
            return True
        time.sleep(0.7)
    return False


# ----------------------------------------------------------------
# Browser shell: profile copy + headless launch on the copy.
# Follows wb_perplexity_brave.py; only DST / PORT / labels differ.
# ----------------------------------------------------------------

def refresh_copy():
    DST.mkdir(parents=True, exist_ok=True)
    (DST / "Default").mkdir(exist_ok=True)
    subprocess.run(["cp", "-f", str(SRC / "Local State"),
                    str(DST / "Local State")], check=True)
    subprocess.run(
        ["rsync", "-a", "--delete",
         "--exclude", "Cache", "--exclude", "Code Cache",
         "--exclude", "GPUCache", "--exclude", "GrShaderCache",
         "--exclude", "ShaderCache", "--exclude", "Service Worker",
         str(SRC / "Default") + "/", str(DST / "Default") + "/"],
        check=True)
    out("GROK-LANE profile copy refreshed")


def desktop_env():
    """Harvest DISPLAY / DBUS from the running desktop Brave so
    the headless instance can reach the same keyring.
    Copied from wb_perplexity_brave.py (unchanged)."""
    env = dict(os.environ)
    try:
        for proc in Path("/proc").iterdir():
            if not proc.name.isdigit():
                continue
            try:
                cmd = (proc / "cmdline").read_bytes()
                if b"opt/brave.com/brave/brave" not in cmd:
                    continue
                raw = (proc / "environ").read_bytes()
                for kv in raw.split(b"\0"):
                    if kv.startswith(b"DISPLAY=") or \
                            kv.startswith(b"DBUS_SESSION_BUS_ADDRESS="):
                        k, _, v = kv.partition(b"=")
                        env[k.decode()] = v.decode(errors="replace")
                return env
            except OSError:
                continue
    except OSError:
        pass
    return env


def launch():
    args = [BRAVE, "--headless=new",
            "--remote-debugging-port=%d" % PORT,
            "--user-data-dir=%s" % DST,
            "--no-first-run", "--no-default-browser-check",
            "--disable-gpu", "about:blank"]
    proc = subprocess.Popen(args, env=desktop_env(),
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            start_new_session=True)
    ver = None
    for _ in range(40):
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/json/version" % PORT,
                    timeout=3) as r:
                ver = json.loads(r.read().decode())
            break
        except Exception:
            time.sleep(1)
    if not ver:
        raise RuntimeError("headless Brave CDP never came up")
    out("GROK-LANE browser=%s pid=%d"
        % (ver.get("Browser"), proc.pid))
    return proc, ver


def kill_lane_instance():
    subprocess.run(["pkill", "-f",
                    "user-data-dir=%s" % DST],
                   capture_output=True)


# ----------------------------------------------------------------
# Grok page probes. Modeled on wb_perplexity_run.py's
# SESSION_JS / ANSWER_POLL_JS / EXTRACT_JS, rewritten for
# grok.com. ALL SELECTORS BELOW ARE UNVERIFIED against the
# live grok.com DOM -- the T5 proof run settles them; treat a
# probe miss as a selector defect first, a session defect only
# after the cookie-metadata check in the healing notes.
# ----------------------------------------------------------------

SESSION_JS = r"""
(() => {
  const vis = (el) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden'
           && s.display !== 'none';
  };
  // UNVERIFIED: grok.com's composer is a textarea or a
  // contenteditable; the Perplexity probe's box test carries
  // over, plus a placeholder/aria sweep for "Ask Grok".
  const boxes = [...document.querySelectorAll(
    'textarea, [contenteditable="true"]')].filter(vis);
  const composer = boxes.some((el) =>
    /ask grok/i.test(el.getAttribute('placeholder') || '')
    || /ask grok/i.test(el.getAttribute('aria-label') || '')
    || /ask grok/i.test(el.getAttribute('data-placeholder') || ''))
    || boxes.length > 0;
  const ctas = [...document.querySelectorAll('a, button')].filter(
    (e) => vis(e) && /^(log in|sign in|sign up)$/i.test(
      (e.innerText || '').trim()));
  // UNVERIFIED: a logged-in grok.com shows an account/avatar
  // control and (usually) a conversation sidebar; a logged-out
  // one shows the sign-in wall. Avatar = any visible img whose
  // alt/src hints at a profile, or a button with an account
  // aria-label.
  const avatar = [...document.querySelectorAll(
    'img, button')].some((e) => vis(e) && (
      /avatar|profile|account/i.test(e.getAttribute('alt') || '')
      || /avatar|profile|account/i.test(
           e.getAttribute('aria-label') || '')
      || /googleusercontent|avatars\//i.test(e.src || '')));
  return {url: location.href, title: document.title,
          hasBox: boxes.length > 0, composer: composer,
          loginCTA: ctas.length > 0, avatar: avatar,
          loginPath: /\/(login|auth|sign-in|sign-up)/.test(
            location.pathname)};
})()
"""

ANSWER_POLL_JS = r"""
(() => {
  const main = document.querySelector('main') || document.body;
  const t = main ? (main.innerText || '') : '';
  // UNVERIFIED: while Grok streams, a Stop control is shown
  // (same heuristic shape as the Perplexity poll).
  const generating = [...document.querySelectorAll(
    'button, [role="button"]')].some((b) =>
      /stop/i.test(b.getAttribute('aria-label') || '')
      || /^stop/i.test((b.innerText || '').trim()));
  return {url: location.href, len: t.length,
          generating: generating};
})()
"""

EXTRACT_JS = r"""
(() => {
  const main = document.querySelector('main') || document.body;
  // UNVERIFIED selectors: Grok renders the exchange as message
  // blocks; candidates are tried in order and the LAST block
  // that is not the composer's own text wins. If none match,
  // fall back to the longest prose-like block in <main> (the
  // EXTRACT_JS fallback shape from wb_perplexity_run).
  const sels = ['[class*="message"]', '[class*="response"]',
                'article', '.prose', '[class*="prose"]',
                '[class*="markdown"]'];
  let blocks = [];
  for (const s of sels) {
    blocks = [...main.querySelectorAll(s)].filter(
      (el) => (el.innerText || '').trim().length > 0);
    if (blocks.length) break;
  }
  let answer = '';
  if (blocks.length) {
    answer = blocks[blocks.length - 1].innerText || '';
  }
  if (!answer) {
    let best = null, bestLen = 0;
    for (const el of main.querySelectorAll('div, section')) {
      const L = (el.innerText || '').length;
      if (L > bestLen) { bestLen = L; best = el; }
    }
    answer = best ? best.innerText : (main.innerText || '');
  }
  return {url: location.href, title: document.title,
          answer: answer};
})()
"""


def probe_session(cdp, session_id):
    try:
        return cdp.evaluate(session_id, SESSION_JS, timeout=15) or {}
    except Exception as exc:
        return {"probe_error": str(exc)[:200]}


def session_logged_in(probe):
    """Same verdict shape as wb_perplexity_run.session_logged_in:
    logged in = a composer box is offered and no login/sign-up
    call-to-action is on the page and we are not on a login
    path. The probe dict lands in the artifact either way."""
    if not probe or probe.get("probe_error"):
        return False
    if probe.get("loginPath"):
        return False
    return bool(probe.get("hasBox")) and not probe.get("loginCTA")


# ----------------------------------------------------------------
# Ask flow: modeled on wb_perplexity_run.run_ask (focus box ->
# Input.insertText -> submit click or Enter -> stability poll
# -> extract). Grok differences: no /search/ thread-URL gate
# (UNVERIFIED what grok.com's post-submit URL looks like, so
# the poll gates on not-generating + stable length only), and
# no citation requirement for "done".
# ----------------------------------------------------------------

def run_ask(cdp, session_id, prompt, data, deadline):
    navigate(cdp, session_id, GROK_URL)
    time.sleep(3)
    probe = probe_session(cdp, session_id)
    data["session_probe"] = probe
    if not session_logged_in(probe):
        data["status"] = "blocked"
        data["blocker"] = "BLOCKED_SESSION"
        data["notes"].append(
            "grok.com session reads logged out in the lane "
            "profile copy (probe: %s). No script handles the "
            "credential: the fix is the operator signed in in hub's "
            "desktop Brave (his own session), then a re-run -- "
            "the copy refresh picks it up."
            % json.dumps(probe)[:300])
        return data
    # Focus the composer and type the prompt.
    cdp.evaluate(session_id, r"""
(() => {
  const box = document.querySelector(
    'textarea, [contenteditable="true"]');
  if (box) { box.focus(); box.click(); return true; }
  return false;
})()""", timeout=15)
    cdp.call("Input.insertText", {"text": prompt},
             session_id=session_id, timeout=15)
    time.sleep(0.6)
    clicked = cdp.evaluate(session_id, r"""
(() => {
  const btns = [...document.querySelectorAll('button')];
  const b = btns.find((x) => /submit|send/i.test(
    x.getAttribute('aria-label') || ''));
  if (b) { b.click(); return true; }
  return false;
})()""", timeout=15)
    if not clicked:
        for ev in ("keyDown", "keyUp"):
            cdp.call("Input.dispatchKeyEvent",
                     {"type": ev, "key": "Enter", "code": "Enter",
                      "windowsVirtualKeyCode": 13,
                      "nativeVirtualKeyCode": 13},
                     session_id=session_id, timeout=15)
    # Wait for a complete, stable response.
    last_len, stable = -1, 0
    poll = {}
    while time.monotonic() < deadline:
        time.sleep(3)
        try:
            poll = cdp.evaluate(session_id, ANSWER_POLL_JS,
                                timeout=15) or {}
        except Exception:
            continue
        if not poll.get("generating"):
            if poll.get("len") == last_len and \
                    poll.get("len", 0) > len(prompt):
                stable += 1
                if stable >= 3:
                    break
            else:
                stable = 0
        last_len = poll.get("len", -1)
    ext = cdp.evaluate(session_id, EXTRACT_JS, timeout=30) or {}
    data["answer"] = (ext.get("answer") or "").strip()
    data["page_url"] = ext.get("url")
    if not data["answer"]:
        data["status"] = "failed"
        data["notes"].append(
            "extraction returned an empty answer (poll tail: %s)"
            % json.dumps(poll)[:300])
    elif data["answer"].strip() == prompt.strip():
        data["status"] = "failed"
        data["notes"].append(
            "extraction captured only the prompt itself -- the "
            "response block selectors in EXTRACT_JS did not "
            "match grok.com's DOM (UNVERIFIED selectors; see "
            "MISSION-SPEC proof notes)")
    else:
        data["status"] = "done"
    return data


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--verify"
    prompt = sys.argv[2] if len(sys.argv) > 2 else ""
    refresh_copy()
    proc = None
    try:
        proc, ver = launch()
        cdp = CDP(ver["webSocketDebuggerUrl"])
        try:
            _tid, session_id = open_session(cdp)
            if mode == "--verify":
                navigate(cdp, session_id, GROK_URL)
                time.sleep(4)
                probe = probe_session(cdp, session_id)
                logged = session_logged_in(probe)
                out("GROK-LANE probe=%s" % json.dumps(probe))
                out("GROK-LANE logged_in=%s" % logged)
                return 0 if logged else 1
            data = {"mode": "ask", "route": "hub-brave-grok",
                    "prompt": prompt, "notes": [],
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "status": "running"}
            data = run_ask(cdp, session_id, prompt, data,
                           time.monotonic() + 300)
            OUTBOX.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            jpath = OUTBOX / ("grok_ask_%s.json" % stamp)
            jpath.write_text(json.dumps(data, indent=1,
                                        ensure_ascii=False),
                             encoding="utf-8")
            out("GROK-LANE status=%s" % data.get("status"))
            out("GROK-LANE answer_head=%s"
                % (data.get("answer") or "")[:400])
            out("GROK-LANE artifact=%s" % jpath)
            return 0 if data.get("status") == "done" else 1
        finally:
            try:
                cdp.close()
            except Exception:
                pass
    finally:
        kill_lane_instance()


if __name__ == "__main__":
    sys.exit(main())
