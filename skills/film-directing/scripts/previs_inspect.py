"""Read back a D2 .blend in background Blender and audit an external event list."""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

sys.path.insert(0, str(Path(__file__).resolve().parent))
import previs_plan as pp
import previs_review as review


def projected(scene,cam,v):
    q = world_to_camera_view(scene,cam,v)
    return Vector((640*q.x, 360*(1-q.y)))


def sample(scene, cam, graph, name):
    obj = scene.objects[name]
    center = obj.matrix_world.translation
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    inv = cam.matrix_world.inverted()
    if any(not cam.data.clip_start < -(inv @ c).z < cam.data.clip_end for c in corners):
        return dict(xy=None, width=None,height=None,margin=None,visible=0,body=None,blockers=[])
    coords = [projected(scene,cam,c) for c in corners]
    xs,ys = zip(*coords)
    x,y = min(xs),min(ys)
    width,height = max(xs)-x,max(ys)-y
    # A ray first tested against the isolated target gives a silhouette sample.
    # Test the identical ray against the whole evaluated scene, including its own actor.
    target = obj.evaluated_get(graph)
    local = obj.matrix_world.inverted()
    origin = cam.matrix_world.translation
    rot = cam.matrix_world.to_3x3()
    count = hits = 0
    blockers = set()
    for u in range(7):
        for v in range(7):
            px,py = x+width*(u+.5)/7, y+height*(v+.5)/7
            ray = rot @ Vector(((px-320)*36/640,(180-py)*36/640,-cam.data.lens))
            if not target.ray_cast(local @ origin, local.to_3x3() @ ray)[0]:
                continue
            count += 1
            if 0 <= px < 640 and 0 <= py < 360:
                hit,_,_,_,first,_ = scene.ray_cast(graph, origin, ray.normalized())
                if hit and (first.name == name or name.endswith(".head") and
                            first.name in {name[:-4]+n for n in ("eyeL","eyeR","nose")}):
                    hits += 1
                elif hit:
                    blockers.add(first.name)
    body = None
    if name.endswith(".chest"):
        foot = obj.parent.matrix_world.translation
        body = round(abs(projected(scene,cam,foot).y-projected(scene,cam,foot+Vector((0,0,1.79))).y),2)
    return dict(xy=[round(k,2) for k in projected(scene,cam,center)],width=round(width,2),
                height=round(height,2),body=body,margin=round(min(x,y,640-max(xs),360-max(ys)),2),
                visible=round(hits/count,3) if count else None,blockers=sorted(blockers))


def inspect(folder, events):
    p = json.loads((folder/"plan.json").read_text(encoding="utf-8"))
    review.validate_events(p, events)
    bpy.ops.wm.open_mainfile(filepath=str(folder/"stage.blend"),load_ui=False,use_scripts=False)
    scene = bpy.context.scene
    cam = scene.camera
    r = scene.render
    pp.require(scene.get("stage_id")==pp.stage_id(p) and scene.frame_start==1 and
               scene.frame_end==p["frames"] and r.fps/r.fps_base==p["fps"] and
               (r.resolution_x,r.resolution_y,r.resolution_percentage)==(640,360,100) and
               r.pixel_aspect_x==r.pixel_aspect_y and cam.data.sensor_width==36 and
               cam.data.type=="PERSP" and cam.data.sensor_fit=="AUTO" and
               not (cam.data.shift_x or cam.data.shift_y), "Incompatible proxy stage")
    tracks = {e["id"]:[] for e in events}
    for f in range(p["frames"]):
        scene.frame_set(f+1)
        shot,eye,look,lens = pp.camera(p,f)
        rotation=(Vector(look)-Vector(eye)).to_track_quat('-Z','Y')
        pp.require(scene.camera==cam and math.dist(cam.matrix_world.translation,eye)<1e-4 and
                   abs(abs(rotation.dot(cam.matrix_world.to_quaternion()))-1)<1e-5 and
                   abs(cam.data.lens-lens)<1e-4, f"Camera mismatch F{f}")
        for item in p["objects"]:
            pp.require(math.dist(scene.objects[item["id"]].matrix_world.translation,
                                 pp.pose(item,f)[:3])<1e-4, f"Blocking mismatch F{f}")
        graph = bpy.context.evaluated_depsgraph_get()
        cache = {}
        for e in events:
            if not e["start"]<=f<e["end"]:
                continue
            for name in [e["target"],e.get("other")]:
                if name and name not in cache:
                    cache[name]=sample(scene,cam,graph,name)
            values = cache[e["target"]].copy()
            second = cache.get(e.get("other"))
            seq = tracks[e["id"]]
            speed = distance = None
            if second and second["xy"] and values["xy"]:
                distance = round(math.dist(values["xy"],second["xy"]),2)
            if seq and seq[-1]["shot"]==shot and seq[-1]["xy"] and values["xy"]:
                speed = round(math.dist(values["xy"],seq[-1]["xy"])*p["fps"],2)
            seq.append(dict(frame=f,shot=shot,eye=eye,look=look,lens=lens,**values,
                            separation=distance,other=second,speed=speed))
    return dict(stage=pp.stage_id(p),plan=review.fingerprint(p),verified_frames=p["frames"],
                events=[review.summarize(e,tracks[e["id"]]) for e in events])


if __name__ == "__main__":
    folder, spec = map(lambda p:Path(p).resolve(),sys.argv[sys.argv.index("--")+1:])
    result=inspect(folder,json.loads(spec.read_text(encoding="utf-8")))
    with (folder/"review.json").open("x",encoding="utf-8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
