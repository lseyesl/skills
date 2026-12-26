"""Project render without bundled Actions, a preset camera or a network connection."""
import json
from pathlib import Path
import runpy
import sys
import tempfile

import bpy

script = Path(__file__).resolve().parents[1] / 'scripts/render_keyframes.py'
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.object.armature_add()
rig = bpy.context.object
rig.data.bones[0].name = 'LeftUpperArm'
for frame, x in [(1, 0), (4, .25), (12, 0)]:
    bone = rig.pose.bones[0]
    bone.location.x = x
    bone.keyframe_insert('location', frame=frame)
bpy.ops.mesh.primitive_cube_add(size=.5, location=(0, 0, 1))
mesh = bpy.context.object
mesh.vertex_groups.new(name='LeftUpperArm').add(list(range(8)), 1, 'REPLACE')
mesh.modifiers.new('Skin', 'ARMATURE').object = rig
clip = dict(action=rig.animation_data.action.name, frame_start=1, frame_end=12,
            loop_hint=False, phase_frame_range=[1, 12],
            phase_markers=[dict(frame=f, phase=str(f), priority=i) for i, f in enumerate([1, 4, 12])])
catalog = dict(rig=rig.name, meshes=[mesh.name], clips={'arm':clip})
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    src = root/'project.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(src))
    data = root/'phases.json'
    data.write_text(json.dumps(catalog))
    for fmt in ('frames','sheet'):
        bpy.ops.wm.open_mainfile(filepath=str(src), use_scripts=False)
        out = root/fmt
        sys.argv = ['blender','--','--catalog',str(data),'--action','arm','--view','left',
                    '--count','3','--format',fmt,'--output',str(out)]
        ns = runpy.run_path(str(script), run_name='__main__')
        result = json.loads((out/'manifest.json').read_text())
        assert result['source_blend'] == str(src)
        assert result['reference_palette']['shaded_polygons'][catalog['meshes'][0]] == 6
        assert [r['source_frame'] for r in result['frames']] == [1,4,12]
        assert len(list(out.glob('*.png'))) == (3 if fmt=='frames' else 1)
        assert result['frames'][1]['duration_seconds'] == 8/result['timing']['source_fps']
    for bad in [dict(phase_frame_range=[1, 11]), dict(loop_hint=True)]:
        try:
            ns['select_phase_markers']({**clip, **bad}, 3, [])
        except ValueError:
            continue
        raise AssertionError('Accepted stale markers or repeated endpoint')
print('POSE_REFERENCE_OK')
