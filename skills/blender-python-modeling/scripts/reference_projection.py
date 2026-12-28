"""Blender worker. Export evaluated world triangles for orthographic masks."""
import sys
from pathlib import Path


def export(path, output, frame):
    import bpy
    import numpy as np
    bpy.ops.wm.open_mainfile(filepath=str(Path(path).resolve()), load_ui=False)
    scene = bpy.context.scene
    scene.frame_set(int(frame))
    graph = bpy.context.evaluated_depsgraph_get()
    meshes = {}
    for obj in scene.objects:
        if obj.type not in {'MESH', 'CURVE', 'SURFACE', 'FONT'} or obj.hide_render:
            continue
        ev = obj.evaluated_get(graph)
        mesh = ev.to_mesh()
        try:
            mesh.calc_loop_triangles()
            if not mesh.loop_triangles:
                continue
            vertices = np.empty(3 * len(mesh.vertices), dtype='f')
            mesh.vertices.foreach_get('co', vertices)
            indices = np.empty(3 * len(mesh.loop_triangles), dtype='i')
            mesh.loop_triangles.foreach_get('vertices', indices)
            matrix = np.asarray(ev.matrix_world)
            world = vertices.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
            meshes['tri_' + str(len(meshes))] = world[indices.reshape(-1, 3)]
            meshes['name_' + str(len(meshes) - 1)] = obj.name
        finally:
            ev.to_mesh_clear()
    if not meshes:
        raise ValueError('No evaluated render geometry')
    np.savez(output, **meshes)


if __name__ == '__main__':
    export(*sys.argv[sys.argv.index('--') + 1:])
