#!/usr/bin/env python3
"""Drain the poop-tracker spool from woodix; print Adny alert blocks and
deliver the boys' notifications.

This tracker's boys' notifications are authorized by Adny's direct order
(2026-12-22 11:44 CST) — unlike yardbot, whose boys' sends stay dark.
Delivery still goes through the fixed templates in poop_tracker.py; the
text is rendered here from the spool record and sent verbatim.

Default mode is DRY: it prints BOYS-MESSAGE (DRY) lines and sends nothing.
Pass --send to actually deliver via the fleet Messenger CLI.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile

SSH_CONFIG = os.path.expanduser("~/.ssh/config_s5")
HOST = "woodix-s5"
SSH_OPTS = ["-F", SSH_CONFIG, "-o", "BatchMode=yes", "-o", "ConnectTimeout=15"]
DEFAULT_BASE = "~/workspace/poop-tracker-2026-12-22"
MESSENGER_CLI = "/opt/hatch/bin/hatch_messenger_cli"

TEMPLATES = {
    "new_turds": "Poop patrol — {new} new pile(s) in the yard, {outstanding} out there now. Can one of you scoop them on your next trip outside? Thanks.",
    "pickup": "Poop patrol — {picked} pile(s) picked up. {outstanding} left out there. Thanks for keeping the yard clean.",
    "clean_yard": "Poop patrol — that's the last of them. The yard is clean. Nice work, thanks.",
    "marker_heads_up": "Poop patrol — heads up: {outstanding} piles are outstanding in the yard.\nMissed so far:\n{missed_list}\nCan someone work on these today? Thanks.",
    "marker_too_much": "Poop patrol — this is too much poo: {outstanding} piles outstanding.\nMissed:\n{missed_list}\nThe yard needs a real cleanup today, please.",
    "marker_capacity": "DANGER, DANGER — YARD AT CAPACITY: {outstanding} piles outstanding.\nMissed:\n{missed_list}\nFull cleanup needed — everybody scoops today.",
    "marker_reminder": "Poop patrol — morning check: still {outstanding} piles outstanding, no improvement since the last alert.\nMissed:\n{missed_list}",
    "marker_all_clear": "Poop patrol — good job: down to {outstanding} pile(s) outstanding. The yard is back under control. Thanks.",
}

# Marker alerts (marker_* templates) also go to their mother; event notifications
# go to the boys only. The record's notify list decides who is sent to.
BOY_THREADS = [("the older boy", "<messenger-thread-id — set at deployment>"),
               ("the younger boy", "<messenger-thread-id — set at deployment>"),
               ("their mother", "<messenger-thread-id — set at deployment>")]


class RelayError(Exception):
    pass


def ssh(remote_cmd, timeout=60):
    try:
        p = subprocess.run(["ssh"] + SSH_OPTS + [HOST, remote_cmd],
                           capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RelayError("ssh timeout: %s" % remote_cmd)
    except OSError as e:
        raise RelayError("ssh exec failed: %s" % e)
    return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace").strip()


def load_state(path):
    state = {"cursor": 0}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                state.update(data)
        except (OSError, ValueError) as e:
            raise RelayError("cannot read state %s: %s" % (path, e))
    state["cursor"] = int(state.get("cursor") or 0)
    return state


def save_state(path, state):
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".relay-state.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def list_spool(cursor, remote_home="~/poop-tracker"):
    rc, out, err = ssh("mkdir -p %s/spool && ls -1 %s/spool/"
                       % (remote_home, remote_home))
    if rc != 0:
        raise RelayError("spool listing failed (rc=%d): %s" % (rc, err))
    items = []
    for name in out.decode("utf-8", "replace").splitlines():
        name = name.strip()
        if not name.endswith(".json"):
            continue
        m = re.search(r"(\d+)", name)
        if not m:
            continue
        seq = int(m.group(1))
        if seq > cursor:
            items.append((seq, name))
    items.sort()
    return items


def fetch_record(seq, name, remote_home="~/poop-tracker"):
    rc, out, err = ssh("cat %s/spool/" % remote_home + shlex.quote(name))
    if rc != 0:
        raise RelayError("cat %s failed (rc=%d): %s" % (name, rc, err))
    try:
        rec = json.loads(out.decode("utf-8"))
        if not isinstance(rec, dict):
            raise ValueError("not an object")
    except ValueError as e:
        rec = {"seq": seq, "kind": "unparseable",
               "detail": "unparseable spool file %s: %s" % (name, e),
               "template_id": None, "template_vars": {}, "notify": []}
    if rec.get("seq") is None:
        rec["seq"] = seq
    return rec


def fetch_snapshot(remote, snaps_dir):
    os.makedirs(snaps_dir, exist_ok=True)
    local = os.path.join(snaps_dir, os.path.basename(remote))
    try:
        p = subprocess.run(["scp", "-q"] + SSH_OPTS + ["%s:%s" % (HOST, remote), local],
                           capture_output=True, timeout=90)
    except (subprocess.TimeoutExpired, OSError) as e:
        return None, "scp failed: %s" % e
    if p.returncode != 0:
        return None, "scp failed (rc=%d): %s" % (p.returncode,
                                        p.stderr.decode("utf-8", "replace").strip())
    return local, None


def render(rec):
    tpl = TEMPLATES.get(rec.get("template_id"))
    if tpl is None:
        return None
    text = tpl
    for k, v in (rec.get("template_vars") or {}).items():
        text = text.replace("{%s}" % k, str(v))
    return text


def send_message(thread, text):
    p = subprocess.run([MESSENGER_CLI, "send", "--cid", thread, "--text-stdin"],
                       input=text.encode(), capture_output=True, timeout=120)
    return p.returncode, p.stdout.decode("utf-8", "replace")[:300], \
        p.stderr.decode("utf-8", "replace")[:300]


def print_record(rec, snaps_dir, send):
    print("POOP-ALERT seq=%s rule=%s ts=%s" % (
        rec.get("seq"), rec.get("rule"), rec.get("ts")))
    print("DETAIL: %s" % (rec.get("detail") if rec.get("detail") is not None else ""))
    snap = rec.get("snapshot")
    if snap:
        local, err = fetch_snapshot(str(snap), snaps_dir)
        if local:
            print("SNAPSHOT: %s" % local)
        else:
            print("SNAPSHOT: none (remote %s; %s)" % (snap, err))
    else:
        print("SNAPSHOT: none")
    notify = [str(x).lower() for x in (rec.get("notify") or [])]
    text = render(rec)
    if text is None:
        if notify:
            print("BOYS-ERROR: unknown template %s" % rec.get("template_id"))
    else:
        for boy, thread in BOY_THREADS:
            if boy not in notify:
                continue
            if rec.get("held_dark"):
                print("HELD-DARK (awaiting Adny's template approval) thread=%s text=%s"
                      % (thread, text))
                continue
            if send:
                rc, out, err = send_message(thread, text)
                print("BOYS-SENT thread=%s rc=%s text=%s" % (thread, rc, text))
                if rc != 0:
                    print("BOYS-SEND-FAILED thread=%s out=%s err=%s" % (thread, out, err))
            else:
                print("BOYS-MESSAGE (DRY — not sent) thread=%s text=%s" % (thread, text))
    print()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Drain poop-tracker spool from woodix")
    ap.add_argument("--state", default=os.path.join(DEFAULT_BASE, "relay-state.json"))
    ap.add_argument("--snaps-dir", default=os.path.join(DEFAULT_BASE, "snaps"))
    ap.add_argument("--send", action="store_true",
                    help="actually send the boys' messages (default: dry)")
    ap.add_argument("--remote-home", default="~/poop-tracker",
                    help="tracker home on woodix (proof: ~/poop-tracker-proof)")
    a = ap.parse_args()
    state_path = os.path.expanduser(a.state)
    snaps_dir = os.path.expanduser(a.snaps_dir)

    try:
        state = load_state(state_path)
        items = list_spool(state["cursor"], a.remote_home)
        records = [fetch_record(seq, name, a.remote_home)
                   for seq, name in items]
    except RelayError as e:
        print("RELAY-ERROR: %s" % e, file=sys.stderr)
        return 1

    for rec in records:
        print_record(rec, snaps_dir, a.send)
        try:
            s = int(rec.get("seq"))
        except (TypeError, ValueError):
            continue
        if s > state["cursor"]:
            state["cursor"] = s
    sys.stdout.flush()

    try:
        save_state(state_path, state)
    except OSError as e:
        print("RELAY-ERROR: cannot save state: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
