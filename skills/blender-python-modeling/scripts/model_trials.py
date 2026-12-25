"""Branch trusted bpy edits from one checkpoint. No automatic promotion."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage_guard import file_input, fingerprint


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def geometry(mesh, topology_only=False):
    data = [len(mesh.vertices), [list(e.vertices) for e in mesh.edges],
            [list(p.vertices) for p in mesh.polygons]]
    if not topology_only:
        data.append([list(v.co) for v in mesh.vertices])
    return fingerprint(data)


def locks(config):
    import bpy
    graph = bpy.context.evaluated_depsgraph_get()
    result = {}
    for name, mode in config["protect"].items():
        obj = bpy.context.scene.objects[name]
        if obj.type != "MESH" or mode not in ("mesh", "topology"):
            raise ValueError(f"Invalid mesh lock: {name} {mode}")
        state = [geometry(obj.data, mode == "topology")]
        if mode == "mesh":
            evaluated = obj.evaluated_get(graph)
            state.extend([geometry(evaluated.data), [list(row) for row in evaluated.matrix_world]])
        result[name] = state
    return result


def worker(root, action, folder):
    import bpy
    config = json.loads((root / "plan.json").read_text())
    baseline = root / "base" / "scene.blend"
    model = folder / "scene.blend"

    def load(path):
        if bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False, load_ui=False) != {'FINISHED'}:
            raise RuntimeError("Cannot open scene")

    def save():
        if bpy.ops.wm.save_as_mainfile(filepath=str(model), relative_remap=True) != {'FINISHED'}:
            raise RuntimeError("Cannot save scene")

    if action == "snapshot":
        load(config["source"]["path"])
        save()
    elif action == "edit":
        load(baseline)
        save()  # Even an ordinary save in the callback targets the branch.
        runpy.run_path(config["edits"][folder.name]["path"])["edit"](bpy.context.scene)
        if Path(bpy.data.filepath) != model or bpy.context.mode != "OBJECT":
            raise RuntimeError("Edit must return in the same file and object mode")
        save()
    else:
        from render_feature_review import render_pair
        load(model)
        state = locks(config)
        if model != baseline and state != json.loads((baseline.parent / "locks.json").read_text()):
            raise RuntimeError("Protected mesh or topology changed")
        write(folder / "locks.json", state)
        for i, camera in enumerate(config["views"]):
            render_pair(model, {"camera": camera}, config, folder, f"view{i}", None)
        write(folder / "review.json", {"version": bpy.app.version_string, "model": file_input(model),
              "images": [file_input(p) for p in sorted(folder.glob("view*.png"))]})


def run(blender, plan, root):
    config = json.loads(plan.read_text())
    config["source"] = file_input(plan.parent / config["source"])
    edits = config["edits"]
    if not edits or not config["views"] or config["resolution"] < 64 or config["samples"] < 1:
        raise ValueError("Need edits, cameras, resolution >= 64 and samples >= 1")
    for key in edits:
        if not key.isascii() or not key.isalnum() or key.lower() == "base":
            raise ValueError("Use distinct ASCII alphanumeric branch names except base")
        edits[key] = file_input(plan.parent / edits[key])
    if len(set(k.lower() for k in edits)) != len(edits):
        raise ValueError("Duplicate branch names")
    root.mkdir(parents=True, exist_ok=False)
    frozen = root / "plan.json"
    write(frozen, config)
    inputs = [config["source"], file_input(frozen)]

    def verify():
        if any(file_input(record["path"]) != record for record in inputs):
            raise RuntimeError("Frozen input changed, aborting run")

    def invoke(action, folder):
        verify()
        with (folder / (action + ".log")).open("w") as log:
            subprocess.run([blender, "--background", "--factory-startup", "--disable-autoexec",
                            "--python-exit-code", "1", "--python", str(Path(__file__).resolve()),
                            "--", str(root), action, str(folder)], check=True,
                           stdout=log, stderr=subprocess.STDOUT, cwd=folder)
        verify()

    def review(folder):
        invoke("review", folder)
        receipt = json.loads((folder / "review.json").read_text())
        if len(receipt["images"]) != 2 * len(config["views"]):
            raise RuntimeError("Incomplete render set")
        inputs.extend([receipt["model"], file_input(folder / "locks.json"), *receipt["images"]])

    base = root / "base"
    base.mkdir()
    invoke("snapshot", base)
    review(base)
    status = {}
    for name, script in edits.items():
        folder = root / name
        folder.mkdir()
        inputs.append(script)
        try:
            invoke("edit", folder)
            review(folder)
            status[name] = "needs_visual_review"
        except (subprocess.CalledProcessError, OSError, ValueError, RuntimeError) as error:
            status[name] = "rejected: " + str(error)
        verify()
    write(root / "results.json", status)
    return all(s == "needs_visual_review" for s in status.values())


if __name__ == "__main__":
    if "--" in sys.argv:
        directory, operation, branch = sys.argv[sys.argv.index("--") + 1:]
        worker(Path(directory), operation, Path(branch))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("plan", type=Path)
        parser.add_argument("out", type=Path)
        parser.add_argument("--blender", default="blender")
        args = parser.parse_args()
        if not run(args.blender, args.plan.resolve(), args.out.resolve()):
            sys.exit("Rejected branches. See results.json and branch logs.")
