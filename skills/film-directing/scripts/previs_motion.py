"""Decode the actual edit in order. Pixel changes complement, never replace viewing."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from PIL import Image, ImageChops, ImageStat

import previs_plan as pp


def analyze(folder):
    p = pp.validate(json.loads((folder/"plan.json").read_text(encoding="utf-8")))
    video = folder/"camera.mp4"
    info = json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
        "-show_entries","stream=avg_frame_rate,width,height","-of","json",str(video)]))["streams"][0]
    num, den = map(int, info["avg_frame_rate"].split("/"))
    pp.require(num==den*p["fps"] and (info["width"],info["height"])==(640,360),"Video format mismatch")
    prev = None
    changes = []
    cuts = {s["start"] for s in p["shots"][1:]}
    with subprocess.Popen(["ffmpeg","-v","error","-xerror","-threads","1","-i",str(video),
                          "-vf","scale=160:90","-vsync","0","-pix_fmt","gray","-f","rawvideo","-"],
                          stdout=subprocess.PIPE) as proc:
        while True:
            buf = proc.stdout.read(160*90)
            if not buf:
                break
            im = Image.frombytes("L",(160,90),buf)
            delta = ImageStat.Stat(ImageChops.difference(im, prev)).mean[0] if prev else 0
            changes.append(dict(frame=len(changes),cut=len(changes) in cuts,luma_delta=round(delta,3)))
            prev=im
        pp.require(proc.wait()==0 and len(changes)==p["frames"],"Decode mismatch")
    return dict(stage=pp.stage_id(p), video=hashlib.sha256(video.read_bytes()).hexdigest(),
                fps=p["fps"], frames=changes)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    print(json.dumps(analyze(parser.parse_args().folder)))
