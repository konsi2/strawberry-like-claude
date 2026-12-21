import sys, os, math, time
import bpy
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import berrygen as bg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'renders')

PREVIEW = '--final' not in sys.argv
RES = 900 if PREVIEW else 1500
SAMPLES = 40 if PREVIEW else 180


def clear_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for m in list(bpy.data.meshes):
        bpy.data.meshes.remove(m)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    for n in list(bpy.data.node_groups):
        bpy.data.node_groups.remove(n)


def look_at(obj, target):
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def setup_cycles(scene, samples=SAMPLES):
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.get_devices()
    ok = False
    for d in prefs.devices:
        d.use = (d.type == 'OPTIX')
        if d.use:
            ok = True
    scene.cycles.device = 'GPU' if ok else 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 5
    scene.cycles.transmission_bounces = 8
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.cycles.sample_clamp_indirect = 8.0
    scene.view_settings.view_transform = 'AgX'
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    scene.view_settings.exposure = 0.0
    scene.render.resolution_x = RES
    scene.render.resolution_y = RES
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.image_settings.compression = 25
    scene.render.film_transparent = False


def make_world(scene, col=(0.008, 0.009, 0.012), strength=0.6):
    w = bpy.data.worlds.get('StudioWorld')
    if w is None:
        w = bpy.data.worlds.new('StudioWorld')
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg_node = nt.nodes.new('ShaderNodeBackground')
    bg_node.inputs['Color'].default_value = (*col, 1.0)
    bg_node.inputs['Strength'].default_value = strength
    nt.links.new(bg_node.outputs[0], out.inputs[0])
    scene.world = w


def add_area(name, loc, target, power, color, size, size_y=None, col=None):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy = power
    data.color = color
    data.shape = 'RECTANGLE' if size_y is not None else 'DISK'
    data.size = size
    if size_y is not None:
        data.size_y = size_y
    obj = bpy.data.objects.new(name, data)
    (col or bpy.context.scene.collection).objects.link(obj)
    obj.location = loc
    look_at(obj, target)
    return obj


def add_spot(name, loc, target, power, color, size_deg, blend=0.6, radius=0.2, col=None):
    data = bpy.data.lights.new(name, 'SPOT')
    data.energy = power
    data.color = color
    data.spot_size = math.radians(size_deg)
    data.spot_blend = blend
    data.shadow_soft_size = radius
    obj = bpy.data.objects.new(name, data)
    (col or bpy.context.scene.collection).objects.link(obj)
    obj.location = loc
    look_at(obj, target)
    return obj


def add_camera(name, loc, target, lens=85.0, fstop=5.6, col=None, focus=None):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.sensor_width = 36.0
    data.sensor_fit = 'AUTO'
    data.clip_start = 0.05
    data.clip_end = 200.0
    data.dof.use_dof = True
    data.dof.aperture_fstop = fstop
    data.dof.focus_object = focus
    obj = bpy.data.objects.new(name, data)
    (col or bpy.context.scene.collection).objects.link(obj)
    obj.location = loc
    look_at(obj, target)
    return obj


def make_mat_simple(name, color, rough=0.6, metallic=0.0, spec=0.5, coat=0.0, coat_rough=0.1):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    p = nt.nodes.new('ShaderNodeBsdfPrincipled')
    p.inputs['Base Color'].default_value = (*color, 1.0)
    p.inputs['Roughness'].default_value = rough
    p.inputs['Metallic'].default_value = metallic
    p.inputs['Specular IOR Level'].default_value = spec
    p.inputs['Coat Weight'].default_value = coat
    p.inputs['Coat Roughness'].default_value = coat_rough
    nt.links.new(p.outputs[0], out.inputs[0])
    return mat


def build_preview_set():
    clear_scene()
    scene = bpy.context.scene
    setup_cycles(scene, SAMPLES)
    make_world(scene)

    col = bpy.data.collections.new('Strawberry'); scene.collection.children.link(col)
    hcol = bpy.data.collections.new('_StrawberryHelpers'); scene.collection.children.link(hcol)
    mats = bg.build_material_set('Hero', 0.88)
    whole = bg.make_whole_berry('Strawberry_Whole', {}, col, mats, helpers_collection=hcol)

    # studio set
    studio = bpy.data.collections.new('Studio'); scene.collection.children.link(studio)
    # floor plane
    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -1.082))
    floor = bpy.context.object
    floor.name = 'Studio_Floor'
    for c in list(floor.users_collection):
        c.objects.unlink(floor)
    studio.objects.link(floor)
    floor.data.materials.append(make_mat_simple('Studio_BlackGloss', (0.006, 0.007, 0.009), rough=0.20, spec=0.5, coat=0.3, coat_rough=0.1))
    # backdrop
    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 3.2, 2.0), rotation=(math.radians(90), 0, 0))
    back = bpy.context.object
    back.name = 'Studio_Backdrop'
    for c in list(back.users_collection):
        c.objects.unlink(back)
    studio.objects.link(back)
    back.data.materials.append(make_mat_simple('Studio_BackdropMat', (0.018, 0.019, 0.022), rough=0.75, spec=0.3))

    # lights
    add_area('Key_Softbox', (-3.8, -4.8, 4.6), (0, 0, 0.2), 700, (1.0, 0.86, 0.73), 3.8, col=studio)
    add_area('Fill_Cool', (4.6, -4.2, 1.1), (0, 0, 0.1), 190, (0.74, 0.86, 1.0), 4.0, col=studio)
    add_area('Rim_Warm_Right', (2.9, 2.0, 2.6), (0, 0, 0.25), 520, (1.0, 0.90, 0.78), 1.2, 4.2, col=studio)
    add_area('Rim_Cool_Left', (-3.0, 1.8, 1.2), (0, 0, 0.2), 360, (0.72, 0.84, 1.0), 1.2, 3.6, col=studio)
    # halo behind on the backdrop
    add_spot('Backdrop_Halo', (0.0, 0.9, 0.3), (0.0, 3.2, 0.4), 380, (1.0, 0.74, 0.58), 55, 0.85, 0.35, col=studio)

    # focus + camera
    focus = bpy.data.objects.new('Focus_Whole', None)
    studio.objects.link(focus)
    focus.location = (0, 0, 0.15)
    cam = add_camera('Cam_Whole', (1.55, -8.4, 0.80), (0.0, 0.0, 0.16), lens=88.0, fstop=5.0, col=studio, focus=focus)
    scene.camera = cam
    return scene, col, studio, whole


def render(scene, filename):
    scene.render.filepath = os.path.join(OUT, filename)
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print('RENDERED', filename, 'in', round(time.time() - t0, 1), 's')


if __name__ == '__main__':
    scene, col, studio, whole = build_preview_set()
    render(scene, 'preview_whole.png')

    # cutaway: hide whole, build back half
    whole['body'].hide_render = True
    if whole['calyx']:
        whole['calyx'].hide_render = True
    mats = bpy.data.materials
    cut = bg.make_cut_half('Strawberry_Cut', {'bend_x': 0.0, 'bend_y': 0.0}, 'back', col,
                           {'skin': mats['Berry_Skin_Hero'], 'seed': mats['Berry_Seed'],
                            'flesh': mats['Berry_CutFlesh'], 'edge': mats['Berry_CutEdge'],
                            'juice': mats['Berry_Juice'], 'calyx': mats['Berry_Calyx'],
                            'calyx_cut': mats['Berry_CalyxCut']})
    focus = bpy.data.objects['Focus_Whole']
    focus.location = (0, 0, 0.1)
    cam = bpy.data.objects['Cam_Whole']
    cam.location = (0.35, -8.9, 0.42)
    look_at(cam, (0.0, 0.0, 0.10))
    cam.data.lens = 90.0
    render(scene, 'preview_cut.png')
