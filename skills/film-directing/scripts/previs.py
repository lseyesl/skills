"""Local Blender preview runner. Every variant consumes exactly the same stage."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont

import previs_plan as pp


def encode(folder, filename, p):
    video = folder / filename
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-framerate", str(p["fps"]),
                    "-i", str(folder/"frames"/"%04d.png"), "-c:v", "libx264", "-crf", "17",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video)], check=True)
    info = subprocess.check_output(["ffprobe", "-v", "error", "-count_frames", "-select_streams",
                                    "v:0", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0",
                                    str(video)], text=True)
    pp.require(int(info) == p["frames"], f"Missing frames in {video}")


def map_view(plans):
    points = []
    for p in plans:
        for shot in p["shots"]:
            points.extend([shot["eye"], shot.get("end_eye", shot["eye"])])
        for o in p["objects"]:
            if o["id"] in p["monitor"] or o["kind"] == "actor":
                points.extend(k[1:3] for k in o["track"])
    xs, ys = zip(*(v[:2] for v in points))
    scale = min(304/(max(xs)-min(xs)+1), 247/(max(ys)-min(ys)+1))
    return lambda x,y: (180+scale*(x-(max(xs)+min(xs))/2), 184-scale*(y-(max(ys)+min(ys))/2))


def diagram(plan, f, label, project):
    panel = Image.new("RGB", (360,360), "#101925")
    draw = ImageDraw.Draw(panel)
    shot, eye, look, lens = pp.camera(plan, f)
    pos = project(*eye[:2])
    for o in plan["objects"]:
        if o["kind"] == "actor" or o["role"] == "floor":
            continue
        x,y,_,yaw = pp.pose(o,f)
        a,b = [v/2 for v in o["size"][:2]]
        co,si = math.cos(math.radians(yaw)),math.sin(math.radians(yaw))
        poly = [project(x+i*co-j*si, y+i*si+j*co) for i,j in [(-a,-b),(a,-b),(a,b),(-a,b)]]
        draw.polygon(poly, tuple(pp.color(plan["mode"],o["role"])))
    angle = math.atan2(eye[1]-look[1],look[0]-eye[0])
    half = math.atan(18/lens)
    if eye[:2] != look[:2]:
        for theta in [angle-half,angle+half]:
            draw.line([pos,(pos[0]+430*math.cos(theta),pos[1]+430*math.sin(theta))],"#4d8295",2)
        draw.line([pos,project(*look[:2])],"#315166",1)
    draw.ellipse((pos[0]-6,pos[1]-6,pos[0]+6,pos[1]+6), "#70e2cc")
    for o in plan["objects"]:
        if o["kind"] != "actor":
            continue
        x,y,_,yaw,_,_,head = pp.pose(o,f)
        u,v = project(x,y)
        t = math.radians(yaw+head)
        draw.ellipse((u-9,v-9,u+9,v+9),tuple(pp.color(plan["mode"],o["role"])))
        draw.line([(u,v),(u+15*math.sin(t),v+15*math.cos(t))], "white", 2)
        draw.text((u-4,v-26),o["id"],"white")
    for top, text in [(0,f"{label}    /    {shot}     {lens:g} mm"),(320,f"TOP    +Y      {f/plan['fps']:.2f} s    F{f:04}")]:
        draw.rectangle((0,top,360,top+40),"#172636")
        draw.text((15,top+11),text,"#c5e3ef",font=ImageFont.load_default(size=16))
    return panel


def run(plans, out, blender):
    for p in plans:
        pp.validate(p)
        pp.require(pp.stage_id(p) == pp.stage_id(plans[0]), "Stage mismatch")
    out.mkdir(parents=True, exist_ok=False)
    project = map_view(plans)
    folders = []
    for i,p in enumerate(plans,1):
        folder = out / f"take{i:02}"
        folder.mkdir()
        folders.append(folder)
        (folder/"plan.json").write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8")
        script = Path(__file__).with_name("previs_blender.py").resolve()
        with (folder/"blender.log").open("w") as log, tempfile.TemporaryDirectory() as tmp:
            subprocess.run([blender, "-b", "--factory-startup", "--disable-autoexec", "-t", "4",
                            "--python-exit-code","1","-P",str(script),"--",str(folder.resolve())],
                           stdout=log, stderr=subprocess.STDOUT, check=True,
                           env=dict(os.environ, XDG_CACHE_HOME=tmp, BLENDER_USER_CONFIG=tmp))
        report = json.loads((folder/"geometry.json").read_text())
        pp.require(report["stage"] == pp.stage_id(p), "Wrong stage consumed")
        encode(folder,"camera.mp4",p)
    (out/"frames").mkdir()
    for f in range(plans[0]["frames"]):
        frame = Image.new("RGB",(1000,360*len(plans)))
        name = f"{f+1:04}.png"
        for i,(folder,p) in enumerate(zip(folders,plans)):
            with Image.open(folder/"frames"/name) as shot:
                frame.paste(shot,(0,i*360))
            frame.paste(diagram(p,f,f"TAKE {i+1:02}",project),(640,i*360))
        frame.save(out/"frames"/name, compress_level=2)
    encode(out,"compare.mp4",plans[0])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--shots", action="append", type=Path, default=[])
    cli.add_argument("--blender", default="blender")
    cli.add_argument("--events", type=Path, help="Optional director review contract")
    args = cli.parse_args()
    base = json.loads(args.plan.read_text(encoding="utf-8"))
    run([base]+[dict(base,shots=json.loads(q.read_text(encoding="utf-8"))) for q in args.shots],
        args.output, args.blender)
    if args.events:
        from previs_feedback import audit
        for i in range(len(args.shots)+1):
            audit(args.output / f"take{i+1:02}", args.events, args.blender)
