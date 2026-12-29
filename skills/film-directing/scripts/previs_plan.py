"""Pure data contract for the film-directing proxy stage. No external assets."""
import hashlib
import json
import math
import re

PALETTES = {
    "diagnostic": ["2374da", "ff7526", "924ed2", "ffdc24", "eb3945", "a7b5c3", "405369", "955730", "568565"],
    "director": ["217989", "cc5132", "774a77", "ffbd31", "9f3124", "c4b8a5", "344252", "75493a", "55736b"],
}
ROLES = "lead partner third key danger wall floor screen nature".split()


def color(mode, role):
    return bytes.fromhex(PALETTES[mode][ROLES.index(role)])


def require(ok, context):
    if not ok:
        raise ValueError(context)


def fields(row, required, optional=""):
    require(isinstance(row, dict) and set(required.split()) <= row.keys()
            <= set((required + " " + optional).split()), f"Check fields: {row}")


def vector(v, n=3):
    require(isinstance(v, list) and len(v) == n and
            all(type(x) in (int, float) and math.isfinite(x) for x in v), f"Bad vector {v}")


def identifier(s):
    require(isinstance(s, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,32}', s), f"Bad ID {s}")


def mix(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


def pose(obj, f):
    track = obj["track"]
    for a, b in zip(track, track[1:]):
        if f < b[0]:
            return mix(a[1:], b[1:], (f - a[0]) / (b[0] - a[0]))
    return track[-1][1:]


def camera(plan, f):
    shot = next(s for s in plan["shots"] if s["start"] <= f < s["end"])
    t = (f - shot["start"]) / max(1, shot["end"] - shot["start"] - 1)
    return (shot["id"], *(mix(shot[k], shot.get("end_" + k, shot[k]), t)
                          for k in ("eye", "look")), shot["lens"])


def validate(p):
    fields(p, "fps frames mode objects monitor shots", "axis windows")
    n = p["frames"]
    require(type(n) is int and n > 0 and type(p["fps"]) is int and 1 <= p["fps"] <= 120, "Timing")
    require(p["mode"] in PALETTES, "Palette")
    ids = set()
    for o in p["objects"]:
        fields(o, "id kind role track", "size")
        identifier(o["id"])
        require(o["id"] not in ids and o["role"] in ROLES, o["id"])
        ids.add(o["id"])
        actor = o["kind"] == "actor"
        require(o["kind"] in ("actor", "box", "ball", "cone", "cylinder"), "Proxy kind")
        if actor:
            require("size" not in o, "Fixed actor scale")
        else:
            vector(o.get("size"))
            require(min(o["size"]) > 0, "Dimensions")
        last = -1
        require(o["track"] and o["track"][0][0] == 0, "Track starts at zero")
        for key in o["track"]:
            vector(key, 8 if actor else 5)
            require(type(key[0]) is int and last < key[0] < n, "Track order")
            last = key[0]
    require(isinstance(p["monitor"], list) and p["monitor"] and set(p["monitor"]) <= ids, "Monitor")
    if "axis" in p:
        require(len(p["axis"]) == len(set(p["axis"])) == 2 and set(p["axis"]) <= ids, "Axis")
    for w in p.get("windows", []):
        fields(w, "id start end", "hidden")
        require(w["id"] in p["monitor"] and type(w.get("hidden", False)) is bool and
                type(w["start"]) is type(w["end"]) is int and 0 <= w["start"] < w["end"] <= n, "Window")
    cursor, names = 0, set()
    for s in p["shots"]:
        fields(s, "id start end eye look lens", "end_eye end_look intent")
        identifier(s["id"])
        require(s["id"] not in names, "Duplicate shot")
        names.add(s["id"])
        require(type(s["start"]) is type(s["end"]) is int and cursor == s["start"] < s["end"] <= n,
                "Shots must tile the timeline")
        cursor = s["end"]
        for k in ("eye", "look", "end_eye", "end_look"):
            if k in s:
                vector(s[k])
        vector([s["lens"]], 1)
        require(1 <= s["lens"] <= 250, "Lens mm")
    require(cursor == n, "Incomplete timeline")
    for f in range(n):
        _, eye, look, _ = camera(p, f)
        require(math.dist(eye, look) > .01, f"Degenerate camera at {f}")
    return p


def stage_id(plan):
    stage = {k: v for k, v in plan.items() if k != "shots"}
    return hashlib.sha256(json.dumps(stage, sort_keys=True, allow_nan=False).encode()).hexdigest()


def axis_side(a, b, eye):
    d = (b[0]-a[0])*(eye[1]-a[1]) - (b[1]-a[1])*(eye[0]-a[0])
    return 0 if abs(d) < 1e-6 else (1 if d > 0 else -1)


def review(p, rows):
    cuts, crossings, windows = [], [], []
    last_side = 0
    for i, row in enumerate(rows):
        side = row["side"]
        if side and last_side and side != last_side:
            crossings.append(i)
        last_side = side or last_side
        if i and row["shot"] != rows[i-1]["shot"]:
            jumps = {}
            for name in p["monitor"]:
                a, b = [r["samples"][name] for r in rows[i-1:i+1]]
                jumps[name] = round(math.dist(a["xy"], b["xy"]), 4) if a["hits"] and b["hits"] else None
            cuts.append(dict(frame=i, anchor_delta=jumps))
    for w in p.get("windows", []):
        segment = rows[w["start"]:w["end"]]
        bad = [r["frame"] for r in segment if bool(r["samples"][w["id"]]["hits"]) == w.get("hidden", False)]
        edge = [r["frame"] for r in segment if r["samples"][w["id"]]["edge_risk"]]
        windows.append(dict(**w, inspect=bad, edge_risk=[] if w.get("hidden") else edge))
    return dict(stage=stage_id(p), cuts=cuts, axis_changes=crossings, windows=windows,
                shot_frames=[s["end"]-s["start"] for s in p["shots"]], frames=rows)
