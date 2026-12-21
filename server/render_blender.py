"""Blender entrypoint for the optional Fruit Studio render backend."""
import json
import math
import os
import sys

import bpy
from mathutils import Vector


def main():
    argv = sys.argv
    if '--' not in argv:
        raise SystemExit('usage: blender -b -P render_blender.py -- params.json out.png')
    args = argv[argv.index('--') + 1 :]
    params_path, out_path = args[0], args[1]
    with open(params_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    p = data.get('params', {})
    quality = data.get('quality', 'preview')

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    scripts = os.path.join(root, 'scripts')
    sys.path.insert(0, scripts)
    import berrygen as bg

    # fresh scene
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 96 if quality == 'final' else 40
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1400 if quality == 'final' else 900
    scene.render.resolution_y = 1050 if quality == 'final' else 680
    scene.render.film_transparent = False
    scene.render.filepath = out_path
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass

    world = bpy.data.worlds.new('World')
    scene.world = world
    world.use_nodes = True
    bg_node = world.node_tree.nodes.get('Background')
    if bg_node:
        bg_node.inputs[0].default_value = (0.008, 0.009, 0.012, 1.0)
        bg_node.inputs[1].default_value = 0.45

    col = bpy.data.collections.new('Fruit')
    scene.collection.children.link(col)

    def simple_mat(name, color, rough=0.4):
        m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get('Principled BSDF')
        if bsdf:
            bsdf.inputs['Base Color'].default_value = (*color, 1.0)
            bsdf.inputs['Roughness'].default_value = rough
        return m

    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -1.082))
    floor = bpy.context.object
    floor.name = 'Studio_Floor'
    floor.data.materials.append(simple_mat('Floor', (0.006, 0.007, 0.01), 0.22))

    def add_area(name, loc, target, energy, color, size):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.energy = energy
        ld.color = color
        ld.shape = 'DISK'
        ld.size = size
        ob = bpy.data.objects.new(name, ld)
        col.objects.link(ob)
        ob.location = loc
        direction = Vector(target) - Vector(loc)
        ob.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()

    add_area('Key', (-4.8, -6.2, 5.6), (0, 0, 0.15), 1150, (1.0, 0.86, 0.73), 4.6)
    add_area('Fill', (5.6, -5.2, 1.5), (0.1, 0, 0.05), 300, (0.74, 0.86, 1.0), 4.6)
    add_area('Rim', (-4.4, 2.2, 1.5), (-0.6, 0, 0.2), 560, (0.72, 0.84, 1.0), 4.2)

    # shape params for berrygen (snake_case)
    defaults = dict(bg.DEFAULTS)
    bp = dict(defaults)
    mapping = {
        'height': 'height',
        'width': 'width',
        'shoulder': 'shoulder',
        'taper': 'taper',
        'asymmetry': 'asymmetry',
        'bend_x': 'bend_x',
        'bend_y': 'bend_y',
        'ripeness': 'ripeness',
        'seed_count': 'seedCount',
        'seed_size': 'seedSize',
        'dimple_depth': 'dimpleDepth',
        'dimple_radius': 'dimpleRadius',
        'calyx_size': 'calyxSize',
        'calyx_leaves': 'calyxLeaves',
        'seed': 'seed',
    }
    for pk, wk in mapping.items():
        if wk in p:
            bp[pk] = p[wk]
    if 'depthRatio' in p:
        bp['depth'] = float(p.get('width', bp['width'])) * float(p['depthRatio'])
    bp['bend_x'] = -float(p.get('bendX', 0.0))
    bp['bend_y'] = float(p.get('bendY', 0.0))

    mats = bg.build_material_set('Web', float(p.get('ripeness', 0.88)))
    cut = p.get('viewMode') in ('cut', 'cells')
    if cut:
        res = bg.make_cut_half('Fruit_Cut', bp, 'back', col, mats, add_calyx=True)
        body = res['body']
    else:
        res = bg.make_whole_berry('Fruit_Whole', bp, col, mats, add_calyx=True)
        body = res['body']
    if 'bendX' in p:
        body.rotation_euler[2] = math.radians(float(p.get('bendX', 0.0)) * 40)

    cam_data = bpy.data.cameras.new('Cam')
    cam_data.lens = 82
    cam = bpy.data.objects.new('Cam', cam_data)
    scene.collection.objects.link(cam)
    cam.location = (0.55, -10.8, 1.05) if cut else (0.55, -8.2, 0.6)
    target = Vector((0, 0, 0.05))
    cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam

    bpy.ops.render.render(write_still=True)
    print('RENDERED', out_path)


if __name__ == '__main__':
    main()
