#!/usr/bin/env python3
"""poop_tracker: counts dog-poop piles in yard snapshots and tracks pickups.

Own module, built on the yardbot rails (same spool/record style, same SSH
relay pattern) but independent of yardbot's boys_sends_enabled flag — this
tracker's notifications to the two boys were authorized by Adny's direct
order of 2026-12-22 11:44 CST.

Vision is a FREE local model only (Ollama on woodix, default moondream).
No paid API is called anywhere in this program; there is no code path that
can spend money.

Input: snapshot JPEGs dropped into ~/poop-tracker/inbox/ as
    <name>.jpg + <name>.json   (sidecar: camera, zone, ts, source,
                                person_event)
Yardbot event snapshots and the scheduled sweeps land here once the NVR
credential exists; until then the inbox is fed by staged test snapshots.

State: ~/poop-tracker/state.json — every counted pile is a persistent
instance keyed by zone + 3x3 grid cell, so re-photographing the same pile
never double-counts. A pile that is missing from pickup_confirmations
consecutive clear snapshots of its zone is recorded as picked up.
"""
import argparse
import base64
import json
import os
import re
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path

DEFAULTS = {
    "timezone": "America/Chicago",
    "home_dir": "~/poop-tracker",
    "ollama": {"base_url": "http://127.0.0.1:11434", "model": "moondream",
               "keep_alive": 0, "timeout_seconds": 240},
    "zones": {"back_yard": {"cameras": ["ch2"]}},
    "pickup_confirmations": 2,
    "poll_seconds": 30,
    "boys_notify": True,
    "notify": {"boys": ["the older boy", "the younger boy"]},
    # Marker alerts (Adny, 2026-12-22 12:03 CST): levels over the
    # OUTSTANDING count. Alerts fire on upward crossings only; while over
    # a marker, at most one reminder per day (at/after reminder_hour,
    # only if the count has not improved). Marker alerts go to the boys
    # AND their mother. They ship DARK (marker_alerts_enabled false) until Adny
    # approves the template wording.
    "markers": {"heads_up": 3, "too_much": 5, "capacity": 8},
    "marker_alerts_enabled": False,
    "alerts_notify": ["the older boy", "the younger boy", "their mother"],
    "reminder_hour": 7,
}

# Vision protocol v2 (measured on this box, 2026-12-22 — see BUILD.md):
# moondream's full-frame JSON count was unreliable (2 of 5 on the proof
# yard) and every positional output it produces is noise (a one-pile
# strip returned four float "rows"). What carries signal: the prose
# point-and-count total (exact in every test) and the per-strip count
# fields. So: the snapshot is cut into 3 vertical strips for a count
# per column, the full-frame prose read sets the TOTAL, and the strip
# counts only distribute that total across columns. Instances are
# tracked per zone+column. Disagreement >= 2 flags the sighting
# low-confidence in the ledger record.
STRIP_PROMPT = (
    # The rows ask is deliberate: a count-only version of this prompt
    # made moondream return EMPTY completions (proof runs 4-6,
    # 2026-12-22, incl. one in a verified clean memory envelope),
    # while this wording reliably produces a reply. The parser reads
    # ONLY the count field — the rows are ignored (measured noise).
    "This is a strip of a yard photo. Count the separate piles of dog "
    "poop (feces) on the grass. Do not count tennis balls, leaves, "
    "sticks or shadows. For each pile say which row of the strip it is "
    "in: top, middle or bottom. Answer ONLY with JSON like: "
    '{"count": 1, "rows": ["bottom"], "yard_visible": true}'
)

PROSE_PROMPT = "Point at each separate pile of dog poop on the grass."

NUMWORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
            "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
            "ten": 10, "eleven": 11, "twelve": 12}

COLS = {"left": 0, "center": 1, "right": 2}
ROWS = {"top": 0, "middle": 1, "bottom": 2}

# Fixed notification templates (Adny orders 2026-12-22 11:44 + 12:03 CST).
# Only the {slots} are filled from state — no free text is ever generated.
TEMPLATES = {
    "new_turds": "Poop patrol — {new} new pile(s) in the yard, {outstanding} out there now. Can one of you scoop them on your next trip outside? Thanks.",
    "pickup": "Poop patrol — {picked} pile(s) picked up. {outstanding} left out there. Thanks for keeping the yard clean.",
    "clean_yard": "Poop patrol — that's the last of them. The yard is clean. Nice work, thanks.",
    # Marker alerts — {missed_list} is built from the ledger: every
    # outstanding pile, oldest first, with its age and yard area.
    "marker_heads_up": "Poop patrol — heads up: {outstanding} piles are outstanding in the yard.\nMissed so far:\n{missed_list}\nCan someone work on these today? Thanks.",
    "marker_too_much": "Poop patrol — this is too much poo: {outstanding} piles outstanding.\nMissed:\n{missed_list}\nThe yard needs a real cleanup today, please.",
    "marker_capacity": "DANGER, DANGER — YARD AT CAPACITY: {outstanding} piles outstanding.\nMissed:\n{missed_list}\nFull cleanup needed — everybody scoops today.",
    "marker_reminder": "Poop patrol — morning check: still {outstanding} piles outstanding, no improvement since the last alert.\nMissed:\n{missed_list}",
    "marker_all_clear": "Poop patrol — good job: down to {outstanding} pile(s) outstanding. The yard is back under control. Thanks.",
}

MARKER_TEMPLATES = {1: "marker_heads_up", 2: "marker_too_much",
                    3: "marker_capacity"}


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def cell_xy(cell):
    try:
        c, r = str(cell).lower().split("-")
        return COLS[c], ROWS[r]
    except Exception:
        return None


def cells_close(a, b):
    xa, xb = cell_xy(a), cell_xy(b)
    if xa is None or xb is None:
        return str(a).lower() == str(b).lower()
    return max(abs(xa[0] - xb[0]), abs(xa[1] - xb[1])) <= 1


class Tracker:
    def __init__(self, home, cfg):
        self.home = Path(home).expanduser()
        self.cfg = cfg
        for d in ("inbox", "snaps", "spool", "processed"):
            (self.home / d).mkdir(parents=True, exist_ok=True)
        self.state_path = self.home / "state.json"
        self.state = self._load_state()

    # ---------- state ----------
    def _load_state(self):
        if self.state_path.exists():
            try:
                s = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(s, dict) and "instances" in s:
                    return s
            except (OSError, ValueError):
                pass
        return {"next_id": 1, "seq": 0, "instances": [], "days": {},
                "processed": [], "errors": [], "marker_level": 0,
                "last_alert": None}

    def save(self):
        atomic_write(self.state_path, json.dumps(self.state, indent=1))
        atomic_write(self.home / "LEDGER.md", render_ledger(self.state))

    def log(self, msg):
        print("[%s] %s" % (now_iso(), msg), flush=True)

    # ---------- vision (free local model only) ----------
    def _ask(self, img_bytes, prompt):
        oc = self.cfg["ollama"]
        b64 = base64.b64encode(img_bytes).decode()
        body = {"model": oc["model"],
                "messages": [{"role": "user", "content": prompt,
                              "images": [b64]}],
                "stream": False, "keep_alive": oc.get("keep_alive", 0),
                "options": {"temperature": 0}}
        req = urllib.request.Request(
            oc["base_url"].rstrip("/") + "/api/chat",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"})
        # One retry on an empty completion: moondream intermittently
        # returns "" under hub contention (measured 2026-12-22). Still
        # fail-closed — a second empty raises through the caller.
        for attempt in (1, 2):
            with urllib.request.urlopen(
                    req, timeout=oc.get("timeout_seconds", 300)) as r:
                out = json.load(r)
            content = out["message"]["content"]
            if content.strip() or attempt == 2:
                return content

    @staticmethod
    def _parse_strip(text):
        # Only the count field is salvaged. Measured 2026-12-22: every
        # positional form moondream returns (word rows, float y-coords)
        # is noise — a strip with ONE real pile returned four float
        # "rows" — while count fields and the prose total carry the
        # signal. Positions are tracked at column granularity only.
        m = re.search(r'"count"\s*:\s*(\d+)', text)
        if not m:
            raise ValueError("strip reply had no count: %r" % text[:160])
        vis = True
        vm = re.search(r'"yard_visible"\s*:\s*(true|false)', text.lower())
        if vm:
            vis = vm.group(1) == "true"
        return int(m.group(1)), vis

    @staticmethod
    def _rescale(counts, total):
        """Distribute `total` across the 3 columns proportionally to the
        strip counts (largest remainder, ties break left-to-right)."""
        s = sum(counts)
        if total <= 0:
            return [0, 0, 0]
        if s <= 0:
            return [0, total, 0]
        quotas = [c * total / float(s) for c in counts]
        base = [int(q) for q in quotas]
        rem = total - sum(base)
        order = sorted(range(3), key=lambda i: (-(quotas[i] - base[i]), i))
        for i in order[:max(0, rem)]:
            base[i] += 1
        return base

    @staticmethod
    def _parse_prose_count(text):
        low = text.lower()
        if "no dog poop" in low or "no piles" in low or "no feces" in low:
            return 0
        m = re.search(r"(\d+|one|two|three|four|five|six|seven|eight|nine|"
                      r"ten|eleven|twelve)\s+(?:separate\s+)?piles", low)
        if not m:
            return None
        tok = m.group(1)
        return int(tok) if tok.isdigit() else NUMWORDS.get(tok)

    def vision_count(self, img_path):
        # Protocol v2 (evidence-based, 2026-12-22): the full-frame prose
        # point-and-count total is PRIMARY (exact on the proof yard in
        # every test); the three strip count-fields only DISTRIBUTE
        # that total across columns. Rows/coordinates from this model
        # are noise and are never used. Disagreement >= 2 between the
        # prose total and the strip sum flags the sighting
        # low-confidence in the ledger record.
        raw = Path(img_path).read_bytes()
        strip_counts, visible_votes, raws = [], 0, []
        try:
            from PIL import Image
            import io
            im = Image.open(img_path).convert("RGB")
            w, h = im.size
            strips = []
            for i in range(3):
                buf = io.BytesIO()
                im.crop((w * i // 3, 0, w * (i + 1) // 3, h)).save(
                    buf, "JPEG", quality=90)
                strips.append(buf.getvalue())
        except Exception:
            strips = [raw, raw, raw]  # no PIL: full frame per column (weak)
        for i in range(3):
            text = self._ask(strips[i], STRIP_PROMPT)
            raws.append(text[:200])
            count, vis = self._parse_strip(text)
            strip_counts.append(count)
            if vis:
                visible_votes += 1
        prose_count = None
        if self.cfg.get("vision", {}).get("cross_check", True):
            try:
                prose = self._ask(raw, PROSE_PROMPT)
                prose_count = self._parse_prose_count(prose)
                raws.append("prose: " + prose[:200])
            except Exception as e:
                raws.append("prose read failed: %s" % e)
        strip_total = sum(strip_counts)
        total = prose_count if prose_count is not None else strip_total
        low_conf = (prose_count is not None
                    and abs(prose_count - strip_total) >= 2)
        cols = self._rescale(strip_counts, total)
        return {"yard_visible": visible_votes >= 2, "count": total,
                "columns": dict(zip(("left", "center", "right"), cols)),
                "strip_counts": strip_counts,
                "prose_count": prose_count, "low_confidence": low_conf,
                "raw": " | ".join(raws)[:900]}

    # ---------- spool (yardbot record style) ----------
    def spool(self, template_id, vars_, snapshot, detail, notify=None,
              held_dark=False):
        if not self.cfg.get("boys_notify", True):
            return None
        self.state["seq"] += 1
        seq = self.state["seq"]
        rec = {"seq": seq, "kind": "poop", "rule": template_id,
               "template_id": template_id, "template_vars": vars_,
               "notify": list(notify or self.cfg["notify"]["boys"]),
               "held_dark": bool(held_dark),
               "ts": now_iso(), "snapshot": snapshot, "detail": detail}
        atomic_write(self.home / "spool" / ("%06d-poop.json" % seq),
                     json.dumps(rec, indent=1))
        self.log("spooled #%d %s%s: %s" % (
            seq, template_id, " (held dark)" if held_dark else "", detail))
        return seq

    # ---------- marker alerts (addition, 2026-12-22 12:03 CST) ----------
    def marker_level(self, outstanding):
        m = self.cfg["markers"]
        if outstanding >= int(m["capacity"]):
            return 3
        if outstanding >= int(m["too_much"]):
            return 2
        if outstanding >= int(m["heads_up"]):
            return 1
        return 0

    @staticmethod
    def age_text(first_seen, now):
        try:
            t0 = datetime.fromisoformat(first_seen)
            secs = max(0, int((now - t0).total_seconds()))
        except Exception:
            return "age unknown"
        days, rem = divmod(secs, 86400)
        hrs, rem = divmod(rem, 3600)
        mins = rem // 60
        if days:
            return "%d day%s %d hr%s" % (days, "s" if days != 1 else "",
                                         hrs, "s" if hrs != 1 else "")
        if hrs:
            return "%d hr%s" % (hrs, "s" if hrs != 1 else "")
        if mins:
            return "%d min" % mins
        return "just now"

    def missed_list(self, now):
        out = [i for i in self.state["instances"]
               if i["status"] == "outstanding"]
        out.sort(key=lambda i: i["first_seen"])
        return "\n".join("- %s — %s — out for %s" % (
            i["id"], i["position"], self.age_text(i["first_seen"], now))
            for i in out) or "- none"

    def evaluate_markers(self, snapshot):
        """Fire marker alerts on upward crossings; one all-clear when the
        yard comes back under the lowest marker; at most one reminder per
        day while over a marker with no improvement. Marker alerts are
        spooled held_dark until Adny approves the templates."""
        now = datetime.now().astimezone()
        total_out = sum(1 for i in self.state["instances"]
                        if i["status"] == "outstanding")
        level = self.marker_level(total_out)
        prev = int(self.state.get("marker_level") or 0)
        dark = not self.cfg.get("marker_alerts_enabled", False)
        notify = list(self.cfg.get("alerts_notify",
                                   ["the older boy", "the younger boy", "their mother"]))
        if level > prev:
            tid = MARKER_TEMPLATES[level]
            self.spool(tid, {"outstanding": total_out,
                             "missed_list": self.missed_list(now)},
                       snapshot,
                       "marker crossed upward to level %d (%s) at %d outstanding"
                       % (level, tid, total_out),
                       notify=notify, held_dark=dark)
            self.state["last_alert"] = {
                "date": now.date().isoformat(), "level": level,
                "outstanding": total_out}
        elif level < prev and level == 0:
            self.spool("marker_all_clear", {"outstanding": total_out},
                       snapshot,
                       "marker cleared: back under heads-up at %d outstanding"
                       % total_out, notify=notify, held_dark=dark)
            self.state["last_alert"] = {
                "date": now.date().isoformat(), "level": 0,
                "outstanding": total_out}
        elif level >= 1 and level == prev:
            last = self.state.get("last_alert") or {}
            if (last.get("date") != now.date().isoformat()
                    and now.hour >= int(self.cfg.get("reminder_hour", 7))
                    and total_out >= int(last.get("outstanding") or 0)):
                self.spool("marker_reminder",
                           {"outstanding": total_out,
                            "missed_list": self.missed_list(now)},
                           snapshot,
                           "daily reminder: still level %d at %d outstanding"
                           % (level, total_out),
                           notify=notify, held_dark=dark)
                self.state["last_alert"] = {
                    "date": now.date().isoformat(), "level": level,
                    "outstanding": total_out}
        self.state["marker_level"] = level

    # ---------- core ----------
    def process_snapshot(self, img_path, meta):
        zone = meta.get("zone") or "back_yard"
        camera = meta.get("camera") or "unknown"
        ts = meta.get("ts") or now_iso()
        day = ts[:10]
        result = self.vision_count(img_path)
        self.log("vision %s zone=%s -> %s" % (img_path.name, zone, result))
        if not result["yard_visible"]:
            self.log("yard not clearly visible; counts unchanged")
            return {"visible": False}

        insts = self.state["instances"]
        outstanding = [i for i in insts
                       if i["zone"] == zone and i["status"] == "outstanding"]
        matched_ids = set()
        new_insts = []
        conf = "low" if result.get("low_confidence") else "normal"

        # Column-slot accounting (protocol v2): instances live in a
        # zone+column slot. The OLDEST `detected` slots in a column
        # count as seen this round; newer slots accrue misses first —
        # so the oldest pile's age in the missed list is never retired
        # by a count dip, and a phantom fresh pile self-retires as a
        # pickup instead of haunting the ledger.
        col_phrase = {"left": "left side", "center": "center",
                      "right": "right side"}
        for col in ("left", "center", "right"):
            detected = int(result["columns"].get(col, 0))
            slots = sorted((i for i in outstanding if i["cell"] == col),
                           key=lambda i: i["id"])
            for inst in slots[:detected]:
                matched_ids.add(inst["id"])
                inst["last_seen"] = ts
                inst["missing"] = 0
                inst.setdefault("sightings", []).append(
                    {"ts": ts, "snapshot": str(img_path), "cell": col,
                     "confidence": conf,
                     "prose_count": result.get("prose_count")})
            for _ in range(max(0, detected - len(slots))):
                nid = "T-%03d" % self.state["next_id"]
                self.state["next_id"] += 1
                inst = {"id": nid, "zone": zone, "camera": camera,
                        "cell": col,
                        "position": "%s of the %s" % (col_phrase[col], zone),
                        "first_seen": ts, "last_seen": ts, "missing": 0,
                        "status": "outstanding", "picked_up_at": None,
                        "sightings": [{"ts": ts, "snapshot": str(img_path),
                                       "cell": col, "confidence": conf,
                                       "prose_count": result.get(
                                           "prose_count")}]}
                insts.append(inst)
                matched_ids.add(nid)
                new_insts.append(inst)

        # Pickups: outstanding instances of this zone not seen this round.
        confirmations = int(self.cfg.get("pickup_confirmations", 2))
        picked = []
        for inst in outstanding:
            if inst["id"] in matched_ids:
                continue
            inst["missing"] = int(inst.get("missing", 0)) + 1
            if inst["missing"] >= confirmations:
                inst["status"] = "picked_up"
                inst["picked_up_at"] = ts
                note = "confirmed gone in %d consecutive clear snapshots" % confirmations
                if meta.get("person_event"):
                    note += "; a person was in the yard shortly before (unnamed — no identity inferred)"
                inst["pickup_note"] = note
                picked.append(inst)

        days = self.state["days"].setdefault(day, {"dropped": 0, "picked_up": 0})
        days["dropped"] += len(new_insts)
        days["picked_up"] += len(picked)
        total_out = sum(1 for i in insts if i["status"] == "outstanding")

        # Spool records point at where the snapshot will live AFTER
        # processing (processed/), not the inbox path it arrived at —
        # the relay fetches it later, when the inbox copy is gone.
        snap_ref = str(self.home / "processed" / img_path.name)
        if new_insts:
            self.spool("new_turds",
                       {"new": len(new_insts), "outstanding": total_out},
                       snap_ref,
                       "%d new pile(s) in %s (%s); %d outstanding" % (
                           len(new_insts), zone,
                           ", ".join(i["position"] for i in new_insts),
                           total_out))
        if picked:
            self.spool("pickup",
                       {"picked": len(picked), "outstanding": total_out},
                       snap_ref,
                       "%d pile(s) picked up in %s (%s); %d outstanding" % (
                           len(picked), zone,
                           ", ".join(i["id"] for i in picked), total_out))
            if total_out == 0:
                self.spool("clean_yard", {}, snap_ref,
                           "yard clean: 0 outstanding after pickup in %s" % zone)
        self.evaluate_markers(snap_ref)
        self.save()
        return {"visible": True, "new": len(new_insts),
                "picked": len(picked), "outstanding": total_out}

    def process_inbox(self):
        inbox = self.home / "inbox"
        done = 0
        for sidecar in sorted(inbox.glob("*.json")):
            img = sidecar.with_suffix(".jpg")
            if not img.exists():
                continue
            try:
                meta = json.loads(sidecar.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
            try:
                self.process_snapshot(img, meta)
            except Exception as e:  # fail closed: counts untouched, and
                # the item STAYS in the inbox — a vision outage must not
                # eat a snapshot; it retries on the next poll/run.
                self.state.setdefault("errors", []).append(
                    {"ts": now_iso(), "file": img.name, "error": str(e)[:300]})
                self.save()
                self.log("ERROR processing %s (left in inbox): %s"
                         % (img.name, e))
                continue
            for p in (img, sidecar):
                os.replace(p, self.home / "processed" / p.name)
            self.state.setdefault("processed", []).append(img.name)
            self.save()
            done += 1
        return done


def render_ledger(state):
    insts = state["instances"]
    out = [i for i in insts if i["status"] == "outstanding"]
    picked = [i for i in insts if i["status"] == "picked_up"]
    lines = ["# Dog Poop Tracker — Ledger", "",
             "Updated: %s" % now_iso(), "",
             "## Right now", "",
             "- **Outstanding in the yard: %d**" % len(out),
             "- Total dropped (all time): %d" % len(insts),
             "- Total picked up (all time): %d" % len(picked), ""]
    lines += ["## Outstanding piles", ""]
    if out:
        lines += ["| ID | Zone | Position | First seen | Last seen |",
                  "|---|---|---|---|---|"]
        for i in out:
            lines.append("| %s | %s | %s | %s | %s |" % (
                i["id"], i["zone"], i["position"], i["first_seen"],
                i["last_seen"]))
    else:
        lines.append("None — yard is clean.")
    lines += ["", "## Picked up", ""]
    if picked:
        lines += ["| ID | Zone | Position | First seen | Picked up |",
                  "|---|---|---|---|---|"]
        for i in picked:
            lines.append("| %s | %s | %s | %s | %s |" % (
                i["id"], i["zone"], i["position"], i["first_seen"],
                i["picked_up_at"]))
    else:
        lines.append("None yet.")
    lines += ["", "## Per-day counts", "",
              "| Date | Dropped | Picked up |", "|---|---|---|"]
    for day in sorted(state.get("days", {})):
        d = state["days"][day]
        lines.append("| %s | %d | %d |" % (day, d["dropped"], d["picked_up"]))
    lines.append("")
    return "\n".join(lines)


def load_cfg(home):
    cfg = json.loads(json.dumps(DEFAULTS))
    p = Path(home).expanduser() / "config.json"
    if p.exists():
        try:
            cfg.update(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return cfg


def main():
    ap = argparse.ArgumentParser(description="Dog poop tracker (free local vision)")
    ap.add_argument("--home", default=DEFAULTS["home_dir"])
    ap.add_argument("--once", action="store_true",
                    help="process the inbox once and exit")
    a = ap.parse_args()
    cfg = load_cfg(a.home)
    t = Tracker(a.home, cfg)
    if a.once:
        n = t.process_inbox()
        t.log("processed %d inbox item(s)" % n)
        return 0
    t.log("poop_tracker running (model=%s, poll=%ss)" % (
        cfg["ollama"]["model"], cfg["poll_seconds"]))
    while True:
        try:
            t.process_inbox()
        except Exception as e:
            t.log("loop error: %s" % e)
        time.sleep(int(cfg["poll_seconds"]))


if __name__ == "__main__":
    sys.exit(main())
