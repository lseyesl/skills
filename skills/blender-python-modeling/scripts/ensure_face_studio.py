"""Check and provision the skill's bundled Face Studio inside Blender."""

import argparse
import ast
from importlib import invalidate_caches
from importlib.util import cache_from_source
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import addon_utils
import bpy

MODULE = "artisan_face_studio_addon"
ASSET = Path(__file__).resolve().parents[1] / "assets" / "addons" / f"{MODULE}.py"


def metadata(path):
    for node in ast.parse(path.read_bytes(), filename=str(path)).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "bl_info" for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise ValueError(f"Missing literal bl_info in {path}")


def state(required, installed):
    preferred, enabled = addon_utils.check(MODULE)
    module = sys.modules.get(MODULE) if enabled else None
    active_version = tuple(module.bl_info.get("version", ())) if module else None
    disk_version = tuple(metadata(installed)["version"]) if installed else None
    active_path = Path(module.__file__).resolve() if module else None
    ready = (preferred and disk_version == required == active_version
             and active_path == installed)
    if ready:
        status = "ready"
    elif ((disk_version and disk_version > required)
          or (active_version and active_version > required)):
        status = "newer"
    elif installed is None:
        status = "missing"
    elif disk_version != required or (enabled and active_version != required):
        status = "version_mismatch"
    else:
        status = "disabled" if not enabled else "needs_reload"
    return dict(status=status, required_version=required, installed_version=disk_version,
                enabled_version=active_version, installed_path=str(installed) if installed else None)


def replace_source(path, data):
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as target:
        staging = Path(target.name)
        try:
            target.write(data)
            target.close()
            staging.replace(path)
        finally:
            staging.unlink(missing_ok=True)


def reset_import(path):
    sys.modules.pop(MODULE, None)
    Path(cache_from_source(str(path))).unlink(missing_ok=True)
    invalidate_caches()
    bpy.utils.refresh_script_paths()


def ensure_face_studio(*, check_only=False):
    expected = metadata(ASSET)
    required = tuple(expected["version"])
    if bpy.app.version < tuple(expected["blender"]):
        raise RuntimeError(f"Face Studio {required} requires Blender {expected['blender']}")

    paths = {candidate.resolve() for directory in addon_utils.paths()
             for candidate in (Path(directory) / ASSET.name, Path(directory) / MODULE / "__init__.py")
             if candidate.is_file()}
    if len(paths) > 1:
        raise RuntimeError(f"Multiple Face Studio installations: {sorted(str(p) for p in paths)}")
    installed = next(iter(paths), None)
    before = state(required, installed)
    if before["status"] == "newer" or check_only or before["status"] == "ready":
        return before

    install = before["installed_version"] != required
    target = installed
    previous_source = None
    if install:
        root = bpy.utils.user_resource("SCRIPTS", path="addons")
        if not root:
            raise RuntimeError("Blender has no user add-on directory")
        target = Path(root).resolve() / ASSET.name
        if installed and installed != target:
            raise RuntimeError(f"Upgrade requires the single-file user installation: {installed}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if installed:
            previous_source = target.read_bytes()

    preferred, enabled = addon_utils.check(MODULE)
    try:
        if preferred or enabled:
            addon_utils.disable(MODULE, default_set=True)
        if install:
            replace_source(target, ASSET.read_bytes())
            reset_import(target)
        elif MODULE in sys.modules:
            reset_import(target)
        addon_utils.enable(MODULE, default_set=True)
        result = state(required, target)
        if result["status"] != "ready":
            raise RuntimeError(f"Face Studio failed the post-install check: {result}")
        if "FINISHED" not in bpy.ops.wm.save_userpref():
            raise RuntimeError("Blender could not save Face Studio preferences")
    except Exception:
        if any(addon_utils.check(MODULE)):
            addon_utils.disable(MODULE, default_set=True)
        if install:
            if previous_source is None:
                target.unlink(missing_ok=True)
            else:
                replace_source(target, previous_source)
            reset_import(target)
        if enabled or preferred:
            addon_utils.enable(MODULE, default_set=preferred)
        raise

    action = ("upgraded" if installed else "installed") if install else "enabled"
    return result | {"action": action, "previous_version": before["installed_version"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Read versions without changing the installation")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    report = ensure_face_studio(check_only=args.check)
    print(json.dumps(report, ensure_ascii=False))
    if report["status"] != "ready":
        raise RuntimeError(f"Face Studio is not ready: {report['status']}")


if __name__ == "__main__":
    main()
