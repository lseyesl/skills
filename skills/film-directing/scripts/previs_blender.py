"""Run only via factory-startup Blender. Author a self-contained, baked proxy scene."""
import json
import math
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import previs_plan as pp


def key(o, field, frame, value):
    setattr(o, field, value)
    o.keyframe_insert(data_path=field, frame=frame + 1)


def mesh(name, kind, size, rgb, parent=None, at=(0, 0, 0)):
    ops = bpy.ops.mesh
    if kind == "box":
        ops.primitive_cube_add(size=1)
    elif kind == "ball":
        ops.primitive_uv_sphere_add(segments=20, ring_count=12, radius=.5)
        bpy.ops.object.shade_smooth()
    elif kind == "cone":
        ops.primitive_cone_add(vertices=24, radius1=.5, depth=1)
    else:
        ops.primitive_cylinder_add(vertices=24, radius=.5, depth=1)
    obj = bpy.context.object
    obj.name, obj.parent, obj.location, obj.scale = name, parent, at, size
    obj.color = [((v / 255 + .055) / 1.055) ** 2.4 for v in rgb] + [1]
    return obj


def pivot(name, parent=None, at=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent, obj.location = parent, at
    obj.empty_display_size = .08
    return obj


def actor(name, rgb):
    root = pivot(name)
    dark = bytes.fromhex("263344")
    pale = bytes.fromhex("ffdead")
    body = mesh(name+".chest", "ball", (.44,.32,.68), rgb, root, (0,0,1.12))
    mesh(name+".belt", "ball", (.39,.30,.27), dark, root, (0,0,.85))
    head = pivot(name+".gaze", root, (0,0,1.58))
    mesh(name+".head", "ball", (.35,.34,.38), pale, head)
    mesh(name+".cap", "ball", (.36,.36,.21), rgb, head, (0,.01,.12))
    mesh(name+".nose", "ball", (.076,.095,.08), pale, head, (0,-.165,-.015))
    arms, legs = [], []
    for i, side in [(-1,"R"), (1,"L")]:
        mesh(name+".eye"+side, "ball", (.04,.04,.055), dark, head, (.074*i,-.152,.033))
        arm = pivot(name+".arm"+side, root, (.23*i,0,1.31))
        arms.append(arm)
        for j in range(2):
            mesh(name+side+str(j), "ball", (.145,.15,.34), rgb, arm, (0,0,-.145-.29*j))
        mesh(name+".hand"+side, "ball", (.16,.16,.16), pale, arm, (0,0,-.58))
        leg = pivot(name+".leg"+side, root, (.108*i,0,.85))
        legs.append(leg)
        mesh(name+".pants"+side, "cylinder", (.176,.19,.75), dark, leg, (0,0,-.38))
        mesh(name+".shoe"+side, "ball", (.19,.32,.16), rgb, leg, (0,-.055,-.77))
    return root, body, arms, legs, head


def belongs(obj, root):
    while obj is not None:
        if obj == root:
            return True
        obj = obj.parent
    return False


def sample(scene, graph, cam, root, target):
    # Cast to a central patch of the proxy, not through other actors or scenery.
    points = [target.matrix_world @ Vector((x,0,z))
              for x in (-.28,0,.28) for z in (-.28,0,.28)]
    projected = [world_to_camera_view(scene, cam, v) for v in points]
    hits = 0
    for v, q in zip(points, projected):
        if not (0 <= q.x <= 1 and 0 <= q.y <= 1 and cam.data.clip_start < q.z < cam.data.clip_end):
            continue
        delta = v - cam.location
        hit, _, _, _, obj, _ = scene.ray_cast(graph, cam.location, delta.normalized(),
                                               distance=delta.length + .001)
        hits += int(hit and belongs(obj, root))
    bounds = [world_to_camera_view(scene, cam, target.matrix_world @ Vector(corner))
              for corner in target.bound_box]
    clipped = any(q.z < cam.data.clip_start or q.z > cam.data.clip_end or
                  not (0 <= q.x <= 1 and 0 <= q.y <= 1) for q in bounds)
    return dict(hits=hits, edge_risk=clipped, xy=[round(projected[4].x,4), round(1-projected[4].y,4)])


def main(path):
    folder = Path(path).resolve()
    p = pp.validate(json.loads((folder/"plan.json").read_text()))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.render_aa = 'FXAA'
    shading = scene.display.shading
    shading.color_type = 'OBJECT'
    shading.light = 'STUDIO'
    shading.show_specular_highlight = False
    scene.view_settings.view_transform = 'Standard'
    scene.render.resolution_x, scene.render.resolution_y = 640, 360
    scene.render.resolution_percentage = 100
    scene.render.fps, scene.frame_end = p["fps"], p["frames"]
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.compression = 12
    scene.render.filepath = '//frames/'
    scene["stage_id"] = pp.stage_id(p)
    proxies = {}
    for item in p["objects"]:
        name = item["id"]
        rgb = pp.color(p["mode"], item["role"])
        if item["kind"] == "actor":
            proxies[name] = actor(name, rgb)
        else:
            obj = mesh(name, item["kind"], item["size"], rgb)
            proxies[name] = (obj, obj)
    bpy.ops.object.camera_add()
    cam = scene.camera = bpy.context.object
    cam.data.clip_start = .025
    cam.rotation_mode = 'QUATERNION'
    for s in p["shots"]:
        scene.timeline_markers.new(s["id"], frame=s["start"]+1)
    rows = []
    stride = {k: 0 for k in proxies}
    for f in range(p["frames"]):
        scene.frame_set(f+1)
        shot, eye, look, lens = pp.camera(p, f)
        key(cam, "location", f, eye)
        key(cam, "rotation_quaternion", f, (Vector(look)-Vector(eye)).to_track_quat('-Z','Y'))
        key(cam.data, "lens", f, lens)
        for item in p["objects"]:
            name = item["id"]
            root, _, *rig = proxies[name]
            a = pp.pose(item, f)
            key(root, "location", f, a[:3])
            key(root, "rotation_euler", f, (0,0,math.radians(a[3])))
            if rig:
                arms, legs, head = rig
                step = math.dist(pp.pose(item, max(0,f-1))[:2], a[:2])
                stride[name] += step * math.tau / 1.35
                swing = min(.38, step*p["fps"]*.25)*math.sin(stride[name])
                for arm, angle in zip(arms, a[4:6]):
                    key(arm, "rotation_euler", f, (-math.radians(angle),0,0))
                for leg, angle in zip(legs, [swing,-swing]):
                    key(leg, "rotation_euler", f, (angle,0,0))
                key(head, "rotation_euler", f, (0,0,math.radians(a[6])))
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        samples = {k:sample(scene, graph, cam, *proxies[k][:2]) for k in p["monitor"]}
        side = pp.axis_side(*(proxies[k][0].location for k in p["axis"]), eye) if "axis" in p else 0
        rows.append(dict(frame=f, shot=shot, side=side, samples=samples))
    scene.frame_set(1)
    (folder/"geometry.json").write_text(json.dumps(pp.review(p,rows),indent=2))
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/"stage.blend"))
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--")+1])
