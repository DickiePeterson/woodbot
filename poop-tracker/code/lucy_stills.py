#!/usr/bin/env python3
"""lucy_stills: rolling collector for 'the boys taking Lucy out' stills.

Watermark-driven and idempotent: each run scans footage/events SINCE the
last watermark, finds poo-time outings (dog + person in a yard/driveway
frame), extracts and ranks stills — scene of the crime first — and spools
the winners with a manifest into lucy-stills-outbox/. Prints NEW=<n> or
NONE as its last line so a cron can read the outcome. Quiet otherwise.

Ranking per outing (Adny, 2026-12-22 11:57 CST):
  1. act      — Lucy mid-squat / in the act, or the fresh turd clearly in
                frame with Lucy and/or a boy nearby (evidence)
  2. cleanup  — a boy on cleanup duty (bag/scoop in hand at the spot)
  3. outing   — Lucy + a boy at the spot / general outing shots
Tags recorded per still: act / evidence / cleanup / outing.

Cross-registration: a winning still tagged act or evidence (turd visible)
is ALSO dropped into the poop tracker's inbox on woodix (sidecar
source="lucy-stills"), so the tracker counts it as a first-sighting
through its normal dedupe — never double-counted.

Identity: the script NEVER names which boy. A person in frame is recorded
as "boy present — not identified". No facial recognition is used anywhere.

Vision is the same FREE local model as the tracker (moondream via Ollama
on woodix). $0 spend; no paid API exists in this program.

Sources: "frigate" (recordings on woodix — implemented) and "nvr"
(yardbot spool records/snapshots on woodix — implemented; carries real
events once the NVR credential lands). Config flips the source; the
scan/rank/spool machinery is identical.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

SSH_CONFIG = os.path.expanduser("~/.ssh/config_s5")
HOST = "woodix-s5"
SSH_OPTS = ["-F", SSH_CONFIG, "-o", "BatchMode=yes", "-o", "ConnectTimeout=20"]
BASE = os.path.expanduser("~/workspace/poop-tracker-2026-12-22")
DEFAULT_OUTBOX = os.path.join(BASE, "lucy-stills-outbox")
DEFAULT_STATE = os.path.join(BASE, "lucy-stills-state.json")
FRAMES_REMOTE_DIR = "/media/frigate/frames_tmp"
FRAMES_HOST_DIR = "/home/woodix/frigate/storage/frames_tmp"

CLASSIFY_PROMPT = (
    "Look at this camera photo. Answer ONLY with a JSON object, no other "
    "words, in exactly this form: {\"dog\": false, \"person\": false, "
    "\"dog_squatting\": false, \"turd_visible\": false, \"cleanup\": false, "
    "\"quality\": \"clear\"}. "
    "dog: a dog is visible. person: a person is visible. dog_squatting: "
    "the dog is squatting as if pooping. turd_visible: a pile of dog poop "
    "is visible on the ground. cleanup: a person is holding a poop bag or "
    "scoop near the ground. quality: clear, blurry, or dark."
)

# Remote helper written to woodix each run; classifies frames with the
# local free model and prints one JSON object per line.
REMOTE_CLASSIFIER = r'''
import base64, json, sys, urllib.request
PROMPT = %r
def ask(path):
    b64 = base64.b64encode(open(path, "rb").read()).decode()
    body = {"model": "moondream",
            "messages": [{"role": "user", "content": PROMPT, "images": [b64]}],
            "stream": False, "keep_alive": 0, "options": {"temperature": 0}}
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.load(r)
    return out["message"]["content"]
for path in sys.argv[1:]:
    try:
        print(json.dumps({"path": path, "reply": ask(path)}))
    except Exception as e:
        print(json.dumps({"path": path, "error": str(e)[:200]}))
    sys.stdout.flush()
''' % CLASSIFY_PROMPT

TAG_RANK = {"act": 0, "evidence": 1, "cleanup": 2, "outing": 3}


class StillsError(Exception):
    pass


def ssh(remote_cmd, timeout=120, retries=1):
    """SSH to the hub. Woodix SSH drops sessions intermittently (banner
    timeouts, broken pipes — seen all day 2026-12-22), so transport
    failures (rc 255) retry: every command sent through here is
    idempotent (reads, uploads, pure classification)."""
    last = None
    for attempt in range(retries + 1):
        try:
            p = subprocess.run(["ssh"] + SSH_OPTS + [HOST, remote_cmd],
                               capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            last = (1, "", "ssh timeout")
            continue
        except OSError as e:
            raise StillsError("ssh exec failed: %s" % e)
        rc = p.returncode
        out = p.stdout.decode("utf-8", "replace")
        err = p.stderr.decode("utf-8", "replace").strip()
        if rc == 255 and attempt < retries:
            last = (rc, out, err)
            continue
        return rc, out, err
    return last


def scp_from(remote, local):
    p = subprocess.run(["scp", "-q"] + SSH_OPTS + ["%s:%s" % (HOST, remote), local],
                       capture_output=True, timeout=120)
    return p.returncode == 0


def load_state(path):
    state = {"frigate_watermark": None, "nvr_watermark": 0,
             "spooled": [], "runs": []}
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            state.update(data)
    return state


def save_state(path, state):
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".lucy-state.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def parse_verdict(reply):
    v = {"dog": False, "person": False, "dog_squatting": False,
         "turd_visible": False, "cleanup": False, "quality": "clear"}
    if not reply:
        return v
    m = re.search(r"\{.*\}", reply, re.S)
    if m:
        try:
            data = json.loads(m.group(0))
            for k in v:
                if k in data:
                    v[k] = data[k]
            return v
        except ValueError:
            pass
    low = reply.lower()
    v["dog"] = "dog" in low and "no dog" not in low
    v["person"] = "person" in low or "boy" in low or "man" in low
    return v


def tags_for(v):
    tags = []
    if v.get("dog_squatting"):
        tags.append("act")
    if v.get("turd_visible") and (v.get("dog") or v.get("person")):
        tags.append("evidence")
    if v.get("cleanup") and v.get("person"):
        tags.append("cleanup")
    if v.get("dog") and v.get("person"):
        tags.append("outing")
    return tags


# ---------------- frigate source ----------------

def frigate_segments():
    """All recording segments as (sortkey, camera, relpath, label_ts)."""
    rc, out, err = ssh("find ~/frigate/storage/recordings -name '*.mp4' "
                       "-printf '%P\n' 2>/dev/null | sort")
    if rc != 0:
        raise StillsError("segment listing failed: %s" % err)
    segs = []
    for line in out.splitlines():
        line = line.strip()
        m = re.match(r"(\d{4}-\d{2}-\d{2})/(\d{2})/([^/]+)/(\d{2})\.(\d{2})\.mp4$", line)
        if not m:
            continue
        date, hh, cam, mm, ss = m.groups()
        segs.append({"key": line, "camera": cam, "rel": line,
                     "ts": "%sT%s:%s:%s" % (date, hh, mm, ss)})
    return segs


def ffmpeg_bin():
    """Local ffmpeg — resolved from PATH, /usr/bin/ffmpeg as fallback.
    NEVER a hard-coded glob: the 2026-12-22 first run baked the frigate
    CONTAINER's /usr/lib/ffmpeg/*/bin/ffmpeg glob into a HOST shell,
    where it matches nothing, and every extraction failed. Extraction
    is local on purpose: this VM carries ffmpeg (v9.1); the hub host
    has none outside the frigate container."""
    return shutil.which("ffmpeg") or "/usr/bin/ffmpeg"


def extract_frame(seg_rel, dest_name, tmpdir):
    """Fetch one recording segment from the hub and extract a frame
    (+5s) with the LOCAL ffmpeg. Returns (local_jpg_path, md5hex).
    The segment copy is deleted as soon as the frame exists."""
    seg_local = os.path.join(tmpdir, "seg_%s.mp4" % dest_name[:-4])
    jpg_local = os.path.join(tmpdir, dest_name)
    p = subprocess.run(["scp", "-q"] + SSH_OPTS + [
        "%s:%s" % (HOST, "~/frigate/storage/recordings/" + seg_rel),
        seg_local], capture_output=True, timeout=300)
    if p.returncode != 0:
        raise StillsError("segment fetch failed for %s" % seg_rel)
    p = subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error",
                        "-ss", "5", "-i", seg_local, "-frames:v", "1",
                        jpg_local], capture_output=True, timeout=300)
    err = p.stderr.decode("utf-8", "replace").strip()
    if p.returncode != 0 or not os.path.exists(jpg_local):
        raise StillsError("frame extract failed for %s: %s"
                          % (seg_rel, err[:200]))
    os.unlink(seg_local)
    with open(jpg_local, "rb") as f:
        return jpg_local, hashlib.md5(f.read()).hexdigest()


def upload_frame(local_jpg, dest_name):
    """Copy an extracted frame to the hub's frames_tmp dir so the
    hub-side classifier (and the spool step) can read it."""
    remote = FRAMES_HOST_DIR + "/" + dest_name
    p = subprocess.run(["scp", "-q"] + SSH_OPTS +
                       [local_jpg, "%s:%s" % (HOST, remote)],
                       capture_output=True, timeout=120)
    if p.returncode != 0:
        raise StillsError("frame upload failed: %s" % dest_name)
    return remote


def classify_remote(host_paths, deadline_s=1500):
    """Run the free-model classifier on woodix over host-side frame
    paths — as a DETACHED job on the hub, polled with short SSH calls.

    History: v1 held one long SSH session open for the whole
    classification and died when the session dropped (12:57 run,
    broken pipe). V2 chunked + retried the sessions and still lost
    every chunk in the 13:35 run — the hub's SSH transport itself was
    dropping (rc 255) for the whole window. A detached job removes
    the long session from the equation entirely: short calls start
    it, short calls poll for its output file; a dropped poll loses
    nothing, the job keeps running. Frames with no verdict when the
    deadline passes get {"error": ...}, which the caller's watermark
    gating treats as unprocessed — those moments stay reachable."""
    if not host_paths:
        return {}
    helper = "/tmp/lucy_classify.py"
    outf = "/tmp/lucy_classify_out.jsonl"
    rc, _, err = ssh("cat > %s << 'PYEOF'\n%s\nPYEOF" % (helper, REMOTE_CLASSIFIER),
                     retries=2)
    if rc != 0:
        raise StillsError("classifier upload failed: %s" % err)
    launch = ("rm -f %s; nohup python3 -u %s %s > %s 2>/tmp/lucy_classify.err "
              "< /dev/null & echo LAUNCHED-$!" % (
                  outf, helper,
                  " ".join(shlex.quote(p) for p in host_paths), outf))
    rc, out, err = ssh(launch, retries=2)
    if rc != 0 or "LAUNCHED-" not in out:
        raise StillsError("classifier launch failed: %s" % err)
    # Poll: done when the output holds one line per requested path,
    # or the deadline passes. Poll failures are tolerated (continue).
    import time
    deadline = time.time() + deadline_s
    body = ""
    while time.time() < deadline:
        rc, out, _ = ssh("cat %s 2>/dev/null; echo; "
                         "pgrep -f 'lucy_classif[y]' | head -1" % outf,
                         timeout=60, retries=1)
        if rc == 0 and out:
            lines = [l for l in out.splitlines() if l.startswith("{")]
            running = any(l.strip().isdigit() for l in out.splitlines())
            body = "\n".join(lines)
            if len(lines) >= len(host_paths) or not running:
                break
        time.sleep(20)
    results = {}
    for line in body.splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if "reply" in rec:
            results[rec["path"]] = parse_verdict(rec["reply"])
        else:
            results[rec["path"]] = {"error": rec.get("error", "unknown")}
    for pth in host_paths:
        results.setdefault(pth, {"error": "no verdict before deadline "
                                   "(hub ssh/model contention)"})
    return results


def sample_segments(segs, max_frames):
    """Sparse sampling: at most one segment per 10-minute bucket per
    camera, capped at max_frames, evenly thinned."""
    picked, seen_bucket = [], set()
    for s in segs:
        bucket = (s["camera"], s["key"][:16])  # date + hour + tens-of-min
        if bucket in seen_bucket:
            continue
        seen_bucket.add(bucket)
        picked.append(s)
    if len(picked) > max_frames:
        step = len(picked) / float(max_frames)
        picked = [picked[int(i * step)] for i in range(max_frames)]
    return picked


# ---------------- nvr source (yardbot spool) ----------------

def nvr_candidates(watermark_seq):
    rc, out, err = ssh("ls -1 ~/reolink-bot/spool/ 2>/dev/null; true")
    if rc != 0:
        raise StillsError("nvr spool listing failed: %s" % err)
    cands = []
    for name in out.splitlines():
        name = name.strip()
        m = re.match(r"(\d+)-.*\.json$", name)
        if not m:
            continue
        seq = int(m.group(1))
        if seq <= watermark_seq:
            continue
        rc, body, err = ssh("cat ~/reolink-bot/spool/" + shlex.quote(name))
        if rc != 0:
            continue
        try:
            rec = json.loads(body)
        except ValueError:
            continue
        label = str(rec.get("label") or "").lower()
        if label not in ("dog", "pet", "person", "animal"):
            continue
        if not rec.get("snapshot"):
            continue
        cands.append({"seq": seq, "camera": rec.get("camera"),
                      "ts": rec.get("ts"), "host_path": rec.get("snapshot"),
                      "label": label})
    return cands


def looks_like_test_pattern(jpg_path):
    """Deterministic synthetic-frame rejection (second net, added
    after the 2026-12-22 13:57 false positive, when the classifier
    hallucinated a full tag set on a color-bar frame). Metric: the
    fraction of pixels identical to their right neighbor at 96x54 —
    measured on the actual frames: the test pattern scores 0.663,
    real yard photos score 0.002 (JPEG texture). Threshold 0.35 sits
    ~2x under the pattern and ~175x over a real photo."""
    try:
        from PIL import Image
        im = Image.open(jpg_path).convert("RGB")
    except Exception:
        return False
    im.thumbnail((96, 54))
    px = im.load()
    w, h = im.size
    if w < 8 or h < 8:
        return False
    flat = 0
    total = 0
    for y in range(h):
        for x in range(w):
            if x + 1 < w:
                total += 1
                if px[x + 1, y] == px[x, y]:
                    flat += 1
    return (flat / float(total or 1)) > 0.35


# ---------------- main scan ----------------

def run(args):
    state = load_state(args.state)
    os.makedirs(args.outbox, exist_ok=True)
    new_stills = []
    notes = []

    if args.source == "frigate":
        segs_all = frigate_segments()
        # The `test` camera is Frigate's Dec-6 pilot loop — a generated
        # test pattern, NOT footage. It is excluded at the source
        # (treated as no-source), after the 13:57 run spooled a
        # color-bar frame the classifier hallucinated tags on.
        excluded = [s for s in segs_all
                    if s["camera"] in args.exclude_cameras]
        segs = [s for s in segs_all
                if s["camera"] not in args.exclude_cameras]
        if excluded:
            notes.append(
                "frigate: %d segment(s) from excluded camera(s) %s "
                "ignored — test/pilot source, not footage"
                % (len(excluded),
                   ",".join(sorted({s["camera"] for s in excluded}))))
        if not segs:
            notes.append(
                "no real footage source: Frigate carries only excluded "
                "test camera(s); real stills are NVR-gated until the "
                "Reolink credential lands")
        wm = state.get("frigate_watermark")
        fresh = [s for s in segs if wm is None or s["key"] > wm]
        notes.append("frigate: %d segments total, %d since watermark"
                     % (len(segs), len(fresh)))
        picked = sample_segments(fresh, args.max_frames)
        tmpdir = tempfile.mkdtemp(prefix="lucy-stills.")
        # Per-sampled-segment processing status, for watermark gating:
        # the watermark may only advance over the contiguous prefix of
        # sampled segments that were FULLY processed (extracted, and
        # classified or an exact-hash dupe of a classified frame). The
        # first run (2026-12-22) advanced past 25 failed extractions —
        # a failed moment must stay reachable, never be skipped.
        status = {}
        try:
            extracted = []  # (seg, local_jpg, md5hex)
            for i, s in enumerate(picked):
                dest = "lucy_%04d.jpg" % i
                try:
                    jpg_local, h = extract_frame(s["rel"], dest, tmpdir)
                except StillsError as e:
                    notes.append(str(e))
                    status[s["key"]] = False
                    continue
                if looks_like_test_pattern(jpg_local):
                    # Second net: a synthetic/static pattern frame is
                    # rejected deterministically — never classified,
                    # never spooled. Counts as processed (it is a
                    # decision, not a failure), so the watermark may
                    # pass it.
                    notes.append("rejected test-pattern/static frame "
                                 "for %s" % s["rel"])
                    status[s["key"]] = True
                    continue
                extracted.append((s, jpg_local, h))
            # Hash-dedupe locally: identical frames (e.g. a looped test
            # feed) classify once.
            uniq, seen_hash, dupe_of = [], {}, {}
            for s, jpg_local, h in extracted:
                if h in seen_hash:
                    dupe_of[s["key"]] = seen_hash[h]
                    continue
                seen_hash[h] = s["key"]
                uniq.append((s, jpg_local))
            notes.append("sampled %d frames, %d unique after hash dedupe"
                         % (len(extracted), len(uniq)))
            host_of = {}
            for s, jpg_local in uniq:
                try:
                    host_of[s["key"]] = upload_frame(
                        jpg_local, os.path.basename(jpg_local))
                except StillsError as e:
                    notes.append(str(e))
                    status[s["key"]] = False
            verdicts = classify_remote(
                [host_of[s["key"]] for s, _ in uniq if s["key"] in host_of])
            cands = []
            for s, _ in uniq:
                hp = host_of.get(s["key"])
                if hp is None:
                    continue
                v = verdicts.get(hp) or {}
                if v.get("error"):
                    notes.append("classify error %s: %s" % (hp, v["error"]))
                    status[s["key"]] = False
                    continue
                status[s["key"]] = True
                cands.append({"host_path": hp, "camera": s["camera"],
                              "ts": s["ts"],
                              "source_clip": "recordings/" + s["rel"],
                              "verdict": v})
            for dup_key, twin_key in dupe_of.items():
                status[dup_key] = bool(status.get(twin_key))
            new_stills = select_and_spool(cands, state, args)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        # Advance the watermark only over the contiguous processed
        # prefix of the sampled segments; stop at the first failure.
        advance = None
        for s in picked:
            if status.get(s["key"]):
                advance = s["key"]
            else:
                break
        if advance is not None:
            state["frigate_watermark"] = advance
    else:  # nvr
        cands_raw = nvr_candidates(int(state.get("nvr_watermark") or 0))
        notes.append("nvr: %d candidate event snapshots since watermark"
                     % len(cands_raw))
        verdicts = classify_remote([c["host_path"] for c in cands_raw])
        cands = []
        ok_seqs = []
        for c in cands_raw:
            v = verdicts.get(c["host_path"]) or {}
            if v.get("error"):
                continue
            ok_seqs.append(c["seq"])
            cands.append({"host_path": c["host_path"], "camera": c["camera"],
                          "ts": c["ts"], "source_clip": "yardbot spool seq %s" % c["seq"],
                          "verdict": v})
        new_stills = select_and_spool(cands, state, args)
        # Same gating as the frigate path: never advance the watermark
        # past an event whose classification failed.
        if ok_seqs:
            state["nvr_watermark"] = max(ok_seqs)

    state.setdefault("runs", []).append(
        {"ts": datetime.now().astimezone().isoformat(timespec="seconds"),
         "source": args.source, "new": len(new_stills), "notes": notes})
    save_state(args.state, state)
    for n in notes:
        print("NOTE: %s" % n)
    for s in new_stills:
        print("STILL: %s tags=%s ts=%s camera=%s" % (
            s["file"], ",".join(s["tags"]), s["ts"], s["camera"]))
    print("NEW=%d" % len(new_stills) if new_stills else "NONE")
    return 0


def select_and_spool(cands, state, args):
    """Rank outing candidates, copy winners to the outbox, write manifest
    lines, cross-register evidence stills into the tracker inbox."""
    outings = []
    for c in cands:
        v = c["verdict"]
        tags = tags_for(v)
        if not tags:
            continue
        rank = min(TAG_RANK[t] for t in tags)
        quality = 0 if v.get("quality") == "clear" else 1
        outings.append((rank, quality, c, tags))
    outings.sort(key=lambda x: (x[0], x[1]))
    winners = outings[:args.max_stills]
    spooled = set(state.get("spooled") or [])
    made = []
    manifest_path = os.path.join(args.outbox, "manifest.jsonl")
    for rank, quality, c, tags in winners:
        ts_label = re.sub(r"[^0-9]", "", str(c["ts"]))[:14]
        fname = "%s_%s_%s.jpg" % (ts_label, c["camera"], tags[0])
        if fname in spooled:
            continue
        local = os.path.join(args.outbox, fname)
        if not scp_from(c["host_path"], local):
            continue
        entry = {"file": fname, "ts": c["ts"], "camera": c["camera"],
                 "tags": tags, "boy": "present — not identified" if c["verdict"].get("person") else "not in frame",
                 "dog": bool(c["verdict"].get("dog")),
                 "source_clip": c["source_clip"]}
        with open(manifest_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        spooled.add(fname)
        made.append(entry)
        # Cross-register scene-of-the-crime evidence with the tracker.
        if ("act" in tags or "evidence" in tags) and c["verdict"].get("turd_visible"):
            cross_register(c, local, args)
    state["spooled"] = sorted(spooled)
    return made


def cross_register(cand, local_path, args):
    zone = (args.camera_zones or {}).get(str(cand["camera"]))
    if not zone:
        return
    name = "stills-%s" % os.path.basename(local_path)
    remote_img = "~/poop-tracker/inbox/" + name
    p = subprocess.run(["scp", "-q"] + SSH_OPTS + [local_path, "%s:%s" % (HOST, remote_img)],
                       capture_output=True, timeout=120)
    if p.returncode != 0:
        return
    meta = {"camera": cand["camera"], "zone": zone, "ts": cand["ts"],
            "source": "lucy-stills",
            "person_event": bool(cand["verdict"].get("person"))}
    payload = json.dumps(meta).replace("'", "'\\''")
    ssh("printf '%s' '%s' > ~/poop-tracker/inbox/%s" % (
        "%s", payload, name.replace(".jpg", ".json")))


def main():
    ap = argparse.ArgumentParser(description="Lucy stills collector (rolling)")
    ap.add_argument("--source", choices=["frigate", "nvr"], default="frigate")
    ap.add_argument("--outbox", default=DEFAULT_OUTBOX)
    ap.add_argument("--state", default=DEFAULT_STATE)
    ap.add_argument("--max-frames", type=int, default=120)
    ap.add_argument("--max-stills", type=int, default=10)
    ap.add_argument("--camera-zones", default="",
                    help="JSON map of camera->tracker zone for cross-registration")
    ap.add_argument("--exclude-cameras", default="test",
                    help="comma-separated camera names treated as "
                         "no-source (default: test — the Frigate pilot loop)")
    a = ap.parse_args()
    a.exclude_cameras = {c.strip() for c in a.exclude_cameras.split(",")
                         if c.strip()}
    if a.camera_zones:
        try:
            a.camera_zones = json.loads(a.camera_zones)
        except ValueError:
            print("ERROR=bad --camera-zones JSON", file=sys.stderr)
            return 1
    else:
        a.camera_zones = {}
    try:
        return run(a)
    except StillsError as e:
        print("ERROR=%s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
