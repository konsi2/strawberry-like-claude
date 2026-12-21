"""Strawberry Gen - procedural cut-open strawberries for Blender 5.x.

Everything is generated in code: parametric berry surface, phyllotaxis seeds,
Geometry Nodes dimples/instancing, procedural shaders and a baked cutaway.
"""
import random

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty)

from . import berrygen as bg

bl_info = {
    "name": "Strawberry Gen",
    "author": "Local build",
    "version": (1, 0, 0),
    "blender": (5, 0, 0),
    "location": "View3D > Sidebar (N) > Strawberry",
    "description": "Procedural cut-open strawberries from Geometry Nodes and shaders",
    "category": "Add Mesh",
}

DEFAULTS = bg.DEFAULTS


class STRAWBERRY_PG_settings(bpy.types.PropertyGroup):
    height: FloatProperty(name="Height", default=DEFAULTS['height'], min=1.6, max=3.1, step=1, precision=2)
    width: FloatProperty(name="Width", default=DEFAULTS['width'], min=1.1, max=2.4, step=1, precision=2)
    shoulder: FloatProperty(name="Shoulders", default=DEFAULTS['shoulder'], min=0.0, max=1.0, step=1, precision=2)
    taper: FloatProperty(name="Tip taper", default=DEFAULTS['taper'], min=0.0, max=1.0, step=1, precision=2)
    bend_x: FloatProperty(name="Bend X", default=DEFAULTS['bend_x'], min=-0.22, max=0.22, step=1, precision=3)
    bend_y: FloatProperty(name="Bend Y", default=DEFAULTS['bend_y'], min=-0.10, max=0.10, step=1, precision=3)
    asymmetry: FloatProperty(name="Asymmetry", default=DEFAULTS['asymmetry'], min=0.0, max=0.09, step=1, precision=3)
    ripeness: FloatProperty(name="Ripeness", default=DEFAULTS['ripeness'], min=0.15, max=1.0, step=1, precision=2)
    seed_count: IntProperty(name="Seed count", default=DEFAULTS['seed_count'], min=180, max=720, step=10)
    seed_size: FloatProperty(name="Seed size", default=DEFAULTS['seed_size'], min=0.65, max=1.35, step=1, precision=2)
    dimple_depth: FloatProperty(name="Dimple depth", default=DEFAULTS['dimple_depth'], min=0.0, max=0.045, step=1, precision=3)
    dimple_radius: FloatProperty(name="Dimple radius", default=DEFAULTS['dimple_radius'], min=0.035, max=0.085, step=1, precision=3)
    calyx_size: FloatProperty(name="Calyx size", default=DEFAULTS['calyx_size'], min=0.65, max=1.35, step=1, precision=2)
    calyx_leaves: IntProperty(name="Calyx leaves", default=DEFAULTS['calyx_leaves'], min=5, max=12)
    seed: IntProperty(name="Random seed", default=DEFAULTS['seed'], min=0, max=99999)

    def to_params(self):
        return {
            'height': self.height, 'width': self.width, 'depth': self.width * (DEFAULTS['depth'] / DEFAULTS['width']),
            'shoulder': self.shoulder, 'taper': self.taper, 'top_dent': DEFAULTS['top_dent'],
            'bend_x': self.bend_x, 'bend_y': self.bend_y, 'asymmetry': self.asymmetry,
            'ripeness': self.ripeness, 'seed_count': self.seed_count, 'seed_size': self.seed_size,
            'dimple_depth': self.dimple_depth, 'dimple_radius': self.dimple_radius,
            'calyx_size': self.calyx_size, 'calyx_leaves': self.calyx_leaves, 'seed': self.seed,
        }


def _next_tag():
    i = 1
    while True:
        tag = 'S%03d' % i
        if bpy.data.materials.get('Berry_Skin_' + tag) is None and not any(
                o.get('berry_tag') == tag for o in bpy.data.objects):
            return tag
        i += 1


def _random_params(base):
    rnd = random.Random()
    p = dict(base)
    p['height'] = round(rnd.uniform(2.0, 2.55), 2)
    p['width'] = round(rnd.uniform(1.55, 1.95), 2)
    p['shoulder'] = round(rnd.uniform(0.30, 0.78), 2)
    p['taper'] = round(rnd.uniform(0.28, 0.80), 2)
    p['bend_x'] = round(rnd.uniform(-0.11, 0.11), 3)
    p['bend_y'] = round(rnd.uniform(-0.04, 0.06), 3)
    p['asymmetry'] = round(rnd.uniform(0.015, 0.055), 3)
    p['ripeness'] = round(rnd.uniform(0.58, 0.98), 2)
    p['seed_count'] = rnd.randint(400, 560)
    p['seed_size'] = round(rnd.uniform(0.88, 1.14), 2)
    p['dimple_radius'] = round(rnd.uniform(0.052, 0.068), 3)
    p['dimple_depth'] = round(rnd.uniform(0.018, 0.030), 3)
    p['calyx_size'] = round(rnd.uniform(0.85, 1.15), 2)
    p['calyx_leaves'] = rnd.randint(6, 10)
    p['seed'] = rnd.randint(0, 99999)
    return p


def _create_berry(context, params, mode):
    scene = context.scene
    col = bg._ensure_collection('Strawberries')
    hcol = bg._ensure_collection('_StrawberryHelpers')
    tag = _next_tag()
    name = 'Strawberry_' + tag
    mats = bg.build_material_set(tag, float(params['ripeness']))
    if mode == 'cut':
        res = bg.make_cut_half(name + '_Cut', params, 'back', col, mats, helpers_collection=hcol, add_calyx=True)
        root = res['body']
    else:
        res = bg.make_whole_berry(name, params, col, mats, helpers_collection=hcol, add_calyx=True)
        root = res['body']
    root['berry_tag'] = tag
    cursor = scene.cursor
    root.location = cursor.location
    root.rotation_euler = cursor.rotation_euler
    for o in context.selected_objects:
        o.select_set(False)
    root.select_set(True)
    context.view_layer.objects.active = root
    if hasattr(context, 'temp_override'):
        pass
    return root, res


class STRAWBERRY_OT_add(bpy.types.Operator):
    bl_idname = "strawberry_gen.add_berry"
    bl_label = "Add Strawberry"
    bl_description = "Create a procedural strawberry at the 3D cursor"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(items=[
        ('whole', 'Whole', 'Whole strawberry with live Geometry Nodes'),
        ('cut', 'Cutaway', 'Back half with a cut face: flesh, core, rays, cavity seeds and juice'),
        ('random', 'Random whole', 'Whole strawberry with randomized parameters'),
    ], default='whole')

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        pg = context.scene.strawberry_gen
        params = pg.to_params()
        if self.mode == 'random':
            params = _random_params(params)
            for k in ('height', 'width', 'shoulder', 'taper', 'bend_x', 'bend_y', 'asymmetry',
                      'ripeness', 'seed_count', 'seed_size', 'dimple_depth', 'dimple_radius',
                      'calyx_size', 'calyx_leaves', 'seed'):
                setattr(pg, k, params[k])
        root, _ = _create_berry(context, params, 'cut' if self.mode == 'cut' else 'whole')
        self.report({'INFO'}, "Created %s" % root.name)
        return {'FINISHED'}


class STRAWBERRY_MT_menu(bpy.types.Menu):
    bl_idname = "VIEW3D_MT_strawberry_menu"
    bl_label = "Strawberry"

    def draw(self, context):
        layout = self.layout
        layout.operator("strawberry_gen.add_berry", text="Whole Strawberry").mode = 'whole'
        layout.operator("strawberry_gen.add_berry", text="Cutaway Strawberry").mode = 'cut'
        layout.operator("strawberry_gen.add_berry", text="Random Strawberry").mode = 'random'


def _menu_func(self, context):
    self.layout.menu("VIEW3D_MT_strawberry_menu", icon='OUTLINER_OB_MESH')


class STRAWBERRY_PT_main(bpy.types.Panel):
    bl_label = "Strawberry"
    bl_idname = "STRAWBERRY_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Strawberry"

    def draw(self, context):
        layout = self.layout
        pg = context.scene.strawberry_gen

        col = layout.column(align=True)
        row = col.row(align=True)
        row.scale_y = 1.35
        row.operator("strawberry_gen.add_berry", text="Add Whole", icon='ADD').mode = 'whole'
        row = col.row(align=True)
        row.scale_y = 1.25
        op = row.operator("strawberry_gen.add_berry", text="Add Cutaway", icon='MOD_MASK')
        op.mode = 'cut'
        row = col.row(align=True)
        row.scale_y = 1.25
        op = row.operator("strawberry_gen.add_berry", text="Randomize New", icon='FILE_REFRESH')
        op.mode = 'random'
        layout.separator()

        box = layout.box()
        box.label(text="Shape")
        box.prop(pg, "height")
        box.prop(pg, "width")
        box.prop(pg, "shoulder")
        box.prop(pg, "taper")
        box.prop(pg, "bend_x")
        box.prop(pg, "bend_y")
        box.prop(pg, "asymmetry")

        box = layout.box()
        box.label(text="Ripeness & skin")
        box.prop(pg, "ripeness")

        box = layout.box()
        box.label(text="Seeds")
        box.prop(pg, "seed_count")
        box.prop(pg, "seed_size")
        box.prop(pg, "dimple_radius")
        box.prop(pg, "dimple_depth")

        box = layout.box()
        box.label(text="Calyx")
        box.prop(pg, "calyx_size")
        box.prop(pg, "calyx_leaves")

        box = layout.box()
        box.prop(pg, "seed")

        layout.separator()
        col = layout.column(align=True)
        col.label(text="Live on the modifier:")
        col.label(text="Dimple Depth / Radius, Seed Scale")
        col.label(text="(Geometry Nodes, non-destructive)")


classes = (
    STRAWBERRY_PG_settings,
    STRAWBERRY_OT_add,
    STRAWBERRY_MT_menu,
    STRAWBERRY_PT_main,
)


def register():
    if hasattr(bpy.types.Scene, "strawberry_gen"):
        raise RuntimeError("Scene.strawberry_gen is already registered")
    registered = []
    try:
        for cls in classes:
            bpy.utils.register_class(cls)
            registered.append(cls)
        bpy.types.Scene.strawberry_gen = PointerProperty(type=STRAWBERRY_PG_settings)
        bpy.types.VIEW3D_MT_mesh_add.append(_menu_func)
    except Exception:
        if hasattr(bpy.types.Scene, "strawberry_gen"):
            del bpy.types.Scene.strawberry_gen
        for cls in reversed(registered):
            bpy.utils.unregister_class(cls)
        raise


def unregister():
    try:
        bpy.types.VIEW3D_MT_mesh_add.remove(_menu_func)
    except Exception:
        pass
    if hasattr(bpy.types.Scene, "strawberry_gen"):
        del bpy.types.Scene.strawberry_gen
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
