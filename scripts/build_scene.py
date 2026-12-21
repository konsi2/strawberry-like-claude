"""Build the final two-strawberry hero scene and optionally render/save it.

Usage:
    blender -b --factory-startup -P strawberry/scripts/build_scene.py -- [--final]
"""
import sys, os, math, time
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import berrygen as bg
from preview import (ROOT, OUT, clear_scene, look_at, setup_cycles, make_world,
                     add_area, add_spot, add_camera, make_mat_simple)

FINAL = '--final' in sys.argv
RES_X = 1600 if FINAL else 1000
RES_Y = 1200 if FINAL else 750
SAMPLES = 180 if FINAL else 40


def main():
    clear_scene()
    scene = bpy.context.scene
    setup_cycles(scene, SAMPLES)
    scene.render.resolution_x = RES_X
    scene.render.resolution_y = RES_Y
    scene.render.resolution_percentage = 100
    make_world(scene, (0.008, 0.009, 0.012), 0.45)

    col = bpy.data.collections.new('Strawberry'); scene.collection.children.link(col)
    hcol = bpy.data.collections.new('_StrawberryHelpers'); scene.collection.children.link(hcol)
    studio = bpy.data.collections.new('Studio'); scene.collection.children.link(studio)

    # floor & backdrop
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -1.082))
    floor = bpy.context.object
    floor.name = 'Studio_Floor'
    for c in list(floor.users_collection):
        c.objects.unlink(floor)
    studio.objects.link(floor)
    floor.data.materials.append(make_mat_simple('Studio_BlackGloss', (0.006, 0.007, 0.009),
                                                rough=0.18, spec=0.5, coat=0.35, coat_rough=0.09))
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 4.2, 2.5), rotation=(math.radians(90), 0, 0))
    back = bpy.context.object
    back.name = 'Studio_Backdrop'
    for c in list(back.users_collection):
        c.objects.unlink(back)
    studio.objects.link(back)
    back.data.materials.append(make_mat_simple('Studio_BackdropMat', (0.016, 0.017, 0.020),
                                               rough=0.75, spec=0.3))

    # lights
    add_area('Key_Softbox', (-4.8, -6.2, 5.6), (0.0, 0.0, 0.15), 1150, (1.0, 0.86, 0.73), 4.6, col=studio)
    add_area('Fill_Cool', (5.6, -5.2, 1.5), (0.1, 0.0, 0.05), 300, (0.74, 0.86, 1.0), 4.6, col=studio)
    add_area('Rim_Warm_Right', (4.2, 2.4, 3.0), (0.6, 0.0, 0.25), 820, (1.0, 0.90, 0.78), 1.4, 5.0, col=studio)
    add_area('Rim_Cool_Left', (-4.4, 2.2, 1.5), (-0.6, 0.0, 0.2), 560, (0.72, 0.84, 1.0), 1.4, 4.2, col=studio)
    add_spot('Backdrop_Halo', (0.0, 1.2, 0.4), (0.0, 4.2, 0.5), 620, (1.0, 0.74, 0.58), 60, 0.85, 0.4, col=studio)

    mats = bg.build_material_set('Hero', 0.88)

    # whole berry on the right, slightly behind
    whole = bg.make_whole_berry('Strawberry_Whole', {'bend_x': 0.05, 'bend_y': 0.0}, col, mats,
                                helpers_collection=hcol)
    whole['body'].location = (1.48, 0.35, 0.0)
    whole['body'].rotation_euler = (0.0, 0.0, math.radians(-14))

    # cutaway half on the left, facing the camera
    cut = bg.make_cut_half('Strawberry_Cut', {'bend_x': 0.0, 'bend_y': 0.0}, 'back', col, mats,
                           helpers_collection=hcol, add_calyx=True)
    cut['body'].location = (-1.02, -0.30, 0.0)
    cut['body'].rotation_euler = (0.0, 0.0, math.radians(7))

    focus = bpy.data.objects.new('Focus_Hero', None)
    studio.objects.link(focus)
    focus.location = (0.1, 0.0, 0.2)
    cam = add_camera('Cam_Hero', (0.95, -12.2, 1.10), (0.05, 0.0, 0.05), lens=82.0, fstop=6.3,
                     col=studio, focus=focus)
    cam.data.dof.use_dof = True
    scene.camera = cam

    out_name = 'hero_final.png' if FINAL else 'hero_preview.png'
    scene.render.filepath = os.path.join(OUT, out_name)
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print('RENDERED', out_name, 'in', round(time.time() - t0, 1), 's')

    if FINAL:
        blend = os.path.join(ROOT, 'strawberry_scene.blend')
        bpy.ops.wm.save_as_mainfile(filepath=blend)
        print('SAVED', blend)


if __name__ == '__main__':
    main()
