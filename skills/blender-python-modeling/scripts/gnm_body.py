"""Generate a GNM Body V4 bind mesh and optional pose references outside Blender."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

BODY_SHA256 = "262c7a3ff1a3b28926b3b251324a58c465eace7a8d1950c9da28f41db3556353"


def check_keys(data, allowed):
    if not isinstance(data, dict) or set(data) - set(allowed):
        raise ValueError(f"Expected an object with fields from {allowed}")


def inputs(config, identity_names, joints):
    check_keys(config, ("identity", "frames", "fps"))
    fps = config.get("fps", 24)
    frames = config.get("frames", [{}])
    if type(fps) is not int or not 1 <= fps <= 120 or not isinstance(frames, list) or not frames:
        raise ValueError("Require nonempty frames and integer fps from 1 to 120")
    identity = np.zeros(len(identity_names), dtype="f")
    params = config.get("identity", {})
    check_keys(params, identity_names)
    for name, value in params.items():
        if type(value) not in (int, float) or (name.startswith("skel_") and value <= -1):
            raise ValueError(f"Invalid identity coefficient: {name}")
        identity[identity_names.index(name)] = value
    rotations = np.zeros((len(frames), len(joints), 3), dtype="f")
    offsets = np.zeros((len(frames), 3), dtype="f")

    def vector(v):
        if not isinstance(v, list) or len(v) != 3 or any(type(x) not in (int, float) for x in v):
            raise ValueError("Expected three numeric components")
        return v

    for i, frame in enumerate(frames):
        check_keys(frame, ("rotations", "translation"))
        pose = frame.get("rotations", {})
        check_keys(pose, joints)
        for name, value in pose.items():
            value = vector(value)
            if "_hand_" in name and name.endswith("_4") and any(value):
                raise ValueError(f"Frame {i + 1}: {name} is a fingertip marker. "
                                 "Rotate the corresponding _1, _2 or _3 joint.")
            rotations[i, joints.index(name)] = value
        offsets[i] = vector(frame.get("translation", [0, 0, 0]))
    if not all(np.isfinite(a).all() for a in (identity, rotations, offsets)):
        raise ValueError("Non-finite input")
    return identity, rotations, offsets, fps


def body_backend():
    try:
        from gnm.shape import gnm_numpy
    except ImportError as exc:
        raise RuntimeError("Install the GNM NumPy backend in the host environment or set "
                           "PYTHONPATH to the GNM 69a73d4 source root") from exc
    if not hasattr(getattr(gnm_numpy, "GNMVariant", None), "BODY"):
        raise RuntimeError(f"GNM Body unavailable in {gnm_numpy.__file__}. Set PYTHONPATH to "
                           "the GNM 69a73d4 source root in a fresh host process.")
    return gnm_numpy


def generate(weights, config, out):
    if out.exists():
        raise FileExistsError(out)
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    if digest != BODY_SHA256:
        raise ValueError("Expected official V4.0 Body weights, check SHA-256")
    backend = body_backend()
    print("GNM Body backend", backend.__file__)
    model = backend.GNM.from_custom_file(str(weights))
    identity, rotations, offsets, fps = inputs(config, list(model.identity_names), list(model.joint_names))
    rig = model.deformation_rig
    bind = model(identity=identity)
    joints = model.joint_positions_bind_pose(identity)
    expected = np.stack([
        model(identity=identity, rotations=model.world_aligned_to_bone_aligned_rotations(r),
              translation=t) for r, t in zip(rotations, offsets)
    ])
    if not all(np.isfinite(a).all() for a in (bind, joints, expected)):
        raise ValueError("Invalid GNM output")
    if bind.shape != (37105, 3) or model.quads.shape != (37000, 4) or len(rig.joint_names) != 88:
        raise ValueError("Unexpected Body topology or rig")
    groups = {str(n): model.vertex_group_indices(n).tolist() for n in model.vertex_group_names}
    with out.open("xb") as file:
        np.savez_compressed(
            file, source=digest, config=json.dumps(config), identity=identity,
            bind=bind, joints=joints, parents=model.joint_parent_indices,
            axes=model.bone_aligned_template_joint_orientations[:, :, 2],
            quads=model.quads, uv=model.quad_uvs_udim, groups=json.dumps(groups),
            names=np.asarray(rig.joint_names, dtype=str), weights=rig.skinning_weights,
            follow=rig.control_joint_indices, drivers=rig.twist_driver_indices,
            fractions=rig.twist_fractions, rotations=rotations, offsets=offsets,
            expected=expected, fps=fps,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    generate(args.weights, json.loads(args.config.read_text()) if args.config else {}, args.output)
