"""Exercise Face Studio installation in a disposable Blender user profile."""

import os
from pathlib import Path
import runpy

import addon_utils
import bpy

skill = Path(__file__).resolve().parents[1]
helper = runpy.run_path(str(skill / "scripts" / "ensure_face_studio.py"))
ensure = helper["ensure_face_studio"]
source = helper["ASSET"]
module = helper["MODULE"]
version = tuple(helper["metadata"](source)["version"])
profile = Path(os.environ["BLENDER_USER_RESOURCES"]).resolve()
target = Path(bpy.utils.user_resource("SCRIPTS", path="addons")) / source.name
assert target.resolve().is_relative_to(profile)
assert not target.exists(), "Use an empty temporary BLENDER_USER_RESOURCES"

assert ensure(check_only=True)["status"] == "missing"
assert not target.exists()
assert ensure()["action"] == "installed"
assert ensure(check_only=True)["enabled_version"] == version
assert hasattr(bpy.types.Scene, "face_studio_stage")
mtime = target.stat().st_mtime_ns
assert ensure()["status"] == "ready"
assert target.stat().st_mtime_ns == mtime

addon_utils.disable(module, default_set=True)
assert ensure(check_only=True)["status"] == "disabled"
assert ensure()["action"] == "enabled"

original = source.read_text(encoding="utf-8")
old = (0, 9, 9)
addon_utils.disable(module, default_set=True)
target.write_text(original.replace(str(version), str(old), 1), encoding="utf-8")
helper["reset_import"](target)
assert tuple(addon_utils.enable(module, default_set=True).bl_info["version"]) == old
before_upgrade = ensure(check_only=True)
assert before_upgrade["status"] == "version_mismatch"
assert before_upgrade["installed_version"] == before_upgrade["enabled_version"] == old
assert ensure()["action"] == "upgraded"
assert ensure(check_only=True)["enabled_version"] == version

newer = (version[0] + 1, 0, 0)
new_source = original.replace(str(version), str(newer), 1)
target.write_text(new_source, encoding="utf-8")
assert ensure()["status"] == "newer"
assert target.read_text(encoding="utf-8") == new_source
assert addon_utils.check(module) == (True, True)

# Restore the tested bundle so a second Blender process can verify persistence.
target.write_text(original, encoding="utf-8")
assert ensure()["status"] == "ready"
print("Face Studio install, reuse, enable, upgrade, and newer-version checks passed")
