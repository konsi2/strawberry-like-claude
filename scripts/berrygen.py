"""Procedural strawberry generator for Blender 5.3 (geometry, shaders, Geometry Nodes).

No external meshes or image textures are used.  All dimensions are in arbitrary
scene units where the default berry is about 2.3 units tall.
"""
import bpy
import bmesh
import math
import numpy as np
from mathutils import Vector, Matrix

GOLDEN_ANGLE = math.pi * (3.0 - math.sqrt(5.0))

DEFAULTS = dict(
    height=2.30, width=1.74, depth=1.62,
    shoulder=0.5, taper=0.5, top_dent=0.14,
    bend_x=0.055, bend_y=0.0, asymmetry=0.035,
    ripeness=0.88,
    seed_count=480, seed_size=1.0,
    dimple_depth=0.024, dimple_radius=0.060,
    calyx_size=1.0, calyx_leaves=8,
    seed=7,
)


# ----------------------------------------------------------------------------
# small helpers
# ----------------------------------------------------------------------------
def srgb(r, g, b, a=1.0):
    """sRGB 0-255 -> linear RGBA tuple for shader inputs."""
    def c(x):
        x = x / 255.0
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
    return (c(r), c(g), c(b), a)


def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, dtype=float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def norm(v, axis=-1, keepdims=True):
    n = np.linalg.norm(v, axis=axis, keepdims=keepdims)
    return v / np.maximum(n, 1e-12)


def hermite_interp(x, xs, ys):
    xs = np.asarray(xs, dtype=float)
    ys = np.asarray(ys, dtype=float)
    x = np.asarray(x, dtype=float)
    h = np.diff(xs)
    d = np.diff(ys) / h
    m = np.zeros_like(ys)
    m[0] = d[0]
    m[-1] = d[-1]
    m[1:-1] = 0.5 * (d[:-1] + d[1:])
    # monotone-ish limiter to avoid overshoot at poles
    for i in range(len(xs) - 1):
        if d[i] == 0:
            m[i] = 0.0
            m[i + 1] = 0.0
        else:
            a = m[i] / d[i]
            b = m[i + 1] / d[i]
            s = a * a + b * b
            if s > 9.0:
                t = 3.0 / math.sqrt(s)
                m[i] = t * a * d[i]
                m[i + 1] = t * b * d[i]
    xc = np.clip(x, xs[0], xs[-1])
    idx = np.clip(np.searchsorted(xs, xc, side='right') - 1, 0, len(xs) - 2)
    hh = h[idx]
    t = (xc - xs[idx]) / hh
    t2 = t * t
    t3 = t2 * t
    h00 = 2 * t3 - 3 * t2 + 1
    h10 = t3 - 2 * t2 + t
    h01 = -2 * t3 + 3 * t2
    h11 = t3 - t2
    return h00 * ys[idx] + h10 * hh * m[idx] + h01 * ys[idx + 1] + h11 * hh * m[idx + 1]


_PROF_V = [0.00, 0.022, 0.060, 0.120, 0.200, 0.300, 0.390, 0.480, 0.580, 0.690, 0.800, 0.885, 0.945, 0.985, 1.00]
_PROF_R = [0.00, 0.230, 0.500, 0.750, 0.920, 0.995, 1.000, 0.950, 0.860, 0.730, 0.570, 0.400, 0.240, 0.105, 0.00]


# ----------------------------------------------------------------------------
# parametric berry surface
# ----------------------------------------------------------------------------
class BerrySurface:
    """Parametric body: u in [0, 2pi), v in [0, 1] top -> bottom tip."""

    def __init__(self, params=None):
        p = dict(DEFAULTS)
        if params:
            p.update(params)
        self.p = p
        rp = np.random.default_rng(int(p.get('seed', 7)) + 101)
        self.ph = rp.uniform(0.0, 2.0 * np.pi, 5)
        self.top_ph = rp.uniform(0, 2 * np.pi)
        self.height = float(p['height'])
        self.width = float(p['width'])
        self.depth = float(p['depth'])
        self.top_dent = float(p['top_dent'])
        self.z_top = self.height * 0.5 + self.top_dent * 0.5
        self.z_tip = self.z_top - self.height
        self.z_attach = self.z_top - self.top_dent + 0.025

    def profile(self, v):
        p = self.p
        v = np.asarray(v, dtype=float)
        base = hermite_interp(v, _PROF_V, _PROF_R)
        base = np.clip(base, 0.0, None)
        sh = (float(p['shoulder']) - 0.5) * 0.42 * np.sin(np.pi * np.clip(v / 0.56, 0, 1)) ** 1.5
        tp = -(float(p['taper']) - 0.5) * 0.62 * np.sin(np.pi * np.clip((v - 0.42) / 0.58, 0, 1)) ** 1.25
        r = np.clip(base * (1.0 + sh + tp), 0.0, None)
        # renormalise so that the widest point matches width/2
        grid = np.linspace(0.0, 1.0, 401)
        b2 = np.clip(hermite_interp(grid, _PROF_V, _PROF_R), 0.0, None)
        s2 = (float(p['shoulder']) - 0.5) * 0.42 * np.sin(np.pi * np.clip(grid / 0.56, 0, 1)) ** 1.5
        t2 = -(float(p['taper']) - 0.5) * 0.62 * np.sin(np.pi * np.clip((grid - 0.42) / 0.58, 0, 1)) ** 1.25
        rmax = float(np.max(b2 * (1.0 + s2 + t2)))
        return r / max(rmax, 1e-9)

    def axis_xy(self, v):
        p = self.p
        v = np.asarray(v, dtype=float)
        k = v ** 1.85
        return float(p['bend_x']) * k, float(p['bend_y']) * k

    def points(self, u, v):
        """Broadcastable evaluation, returns array (..., 3)."""
        p = self.p
        u, v = np.broadcast_arrays(np.asarray(u, dtype=float), np.asarray(v, dtype=float))
        prof = self.profile(v)
        asym = float(p['asymmetry'])
        env = np.sin(np.pi * np.clip(v, 0, 1)) ** 0.55
        ang = (1.0
               + asym * env * (0.62 * np.cos(2 * u + self.ph[0])
                               + 0.30 * np.cos(3 * u + self.ph[1])
                               + 0.20 * np.cos(u + self.ph[2]))
               + asym * 0.75 * (v - 0.36) * np.cos(u + self.ph[3]))
        rx = self.width * 0.5 * prof * ang
        ry = self.depth * 0.5 * prof * ang * (1.0 + 0.045 * np.cos(2 * u + self.ph[4]))
        ax, ay = self.axis_xy(v)
        x = rx * np.cos(u) + ax
        y = ry * np.sin(u) + ay
        z = self.z_top - self.height * v - self.top_dent * np.exp(-(v / 0.086) ** 2)
        # very soft shoulder undulation for an organic silhouette
        z += 0.018 * np.sin(2 * u + self.top_ph) * np.exp(-((v - 0.16) / 0.13) ** 2)
        return np.stack([x, y, z], axis=-1)

    def frame(self, u, v, eps=1.5e-4):
        """Position, outward normal, and tangent pointing down the berry."""
        u = np.asarray(u, dtype=float)
        v = np.asarray(v, dtype=float)
        P = self.points(u, v)
        du = (self.points(u + eps, v) - self.points(u - eps, v)) / (2 * eps)
        dv = (self.points(u, np.clip(v + eps, 0, 1)) - self.points(u, np.clip(v - eps, 0, 1))) / (2 * eps)
        N = norm(np.cross(dv, du))
        # make sure the normal points away from the axis
        ax, ay = self.axis_xy(v)
        radial = np.stack([P[..., 0] - ax, P[..., 1] - ay, np.zeros_like(v)], axis=-1)
        flip = np.sum(N * radial, axis=-1) < 0
        if np.ndim(N) == 1:
            if flip:
                N = -N
        else:
            N[flip] = -N[flip]
        T = norm(dv)
        return P, N, T

    def area_cdf(self, nv=500, nu=48):
        vs = np.linspace(0.02, 0.99, nv)
        us = np.linspace(0, 2 * np.pi, nu, endpoint=False)
        U, V = np.meshgrid(us, vs)
        P = self.points(U, V)
        # quad areas between consecutive v rows
        Pn = np.roll(P, -1, axis=1)
        a = P[:-1]
        b = Pn[:-1]
        c = Pn[1:]
        d = P[1:]
        tri1 = np.cross(b - a, c - a)
        tri2 = np.cross(c - a, d - a)
        area = (np.linalg.norm(tri1, axis=-1) + np.linalg.norm(tri2, axis=-1)) * 0.5
        row = area.sum(axis=1)
        vm = 0.5 * (vs[:-1] + vs[1:])
        cdf = np.concatenate([[0.0], np.cumsum(row)])
        cdf /= cdf[-1]
        return vm, cdf


def seed_layout(surface, params=None, seed=None):
    """Phyllotaxis (golden-angle) seed anchors on the berry surface."""
    p = dict(surface.p)
    if params:
        p.update(params)
    rng = np.random.default_rng(int(p['seed']) if seed is None else int(seed))
    n = int(p['seed_count'])
    vm, cdf = surface.area_cdf()
    q = (np.arange(n) + rng.uniform(0.15, 0.85)) / n
    rng.shuffle(q)
    v = np.interp(q, cdf, np.concatenate([[0.02], vm]))
    # keep seeds away from the calyx insertion and the extreme tip
    vmin, vmax = 0.066, 0.974
    v = vmin + (vmax - vmin) * (v - 0.02) / (0.99 - 0.02)
    u = (np.arange(n) * GOLDEN_ANGLE + rng.uniform(0, 2 * np.pi)) % (2 * np.pi)
    # organic jitter (never enough to break the spiral read)
    u = u + rng.normal(0.0, 0.032, n)
    v = v + rng.normal(0.0, 0.11 / max(n ** 0.5, 1.0), n)
    v = np.clip(v, vmin, vmax)
    # keep seeds off the top attachment dent
    u = np.mod(u, 2 * np.pi)
    P, N, T = surface.frame(u, v)
    size = rng.uniform(0.82, 1.18, n)
    # seed points downward toward the tip, tilted slightly outward
    axis = norm(T * 0.955 + N * 0.30)
    out = dict(u=u, v=v, pos=P, nrm=N, down=T, axis=axis, size=size,
               radius=float(p['dimple_radius']) * (0.78 + 0.40 * size))
    return out


def dimple_field(verts, normals, layout, depth, seed_mask=None):
    """Return displacement (N,) and AO (N,) at body vertices for seed dimples."""
    V = verts.astype(np.float64)
    nv = V.shape[0]
    pos = layout['pos']
    if seed_mask is not None:
        pos = pos[seed_mask]
        rad = layout['radius'][seed_mask]
    else:
        rad = layout['radius']
    if len(pos) == 0:
        return np.zeros(nv), np.zeros(nv)
    disp = np.zeros(nv)
    ao = np.zeros(nv)
    depth = float(depth)
    chunk = 3000
    for s in range(0, nv, chunk):
        e = min(nv, s + chunk)
        d2 = ((V[s:e, None, :] - pos[None, :, :]) ** 2).sum(axis=2)
        rr = rad[None, :]
        g1 = np.exp(-d2 / (rr * rr))
        dd = np.sqrt(np.maximum(d2, 0.0))
        g2 = np.exp(-(((dd - 1.42 * rr) / (0.58 * rr)) ** 2))
        near = (d2 < (2.6 * rr) ** 2)
        g1n = np.where(near, g1, 0.0)
        g2n = np.where(near, g2, 0.0)
        row = np.max(g1n, axis=1)
        rim = np.max(g2n, axis=1)
        ao[s:e] = np.clip(row, 0.0, 1.0)
        disp[s:e] = (-depth * row + depth * 0.15 * rim)
    return disp, ao


# ----------------------------------------------------------------------------
# base seed template
# ----------------------------------------------------------------------------
def seed_template_arrays(seg=14, rings=10):
    """Achene (strawberry seed) shaped along local +Z; returns verts, faces."""
    verts = []
    # top tip pole (+Z)
    verts.append((0.0, 0.0, 0.044))
    for j in range(1, rings):
        th = math.pi * j / rings
        z = math.cos(th)
        r = math.sin(th)
        for i in range(seg):
            ph = 2 * math.pi * i / seg
            # narrower, slightly pointed end at +Z
            taper = 1.0 - 0.40 * max(z, 0.0) ** 1.6
            x = 0.0195 * r * math.cos(ph) * taper
            y = 0.0158 * r * math.sin(ph) * taper
            verts.append((x, y, 0.044 * z))
    verts.append((0.0, 0.0, -0.044))
    faces = []
    # top fan (outward)
    for i in range(seg):
        a = 1 + i
        b = 1 + (i + 1) % seg
        faces.append((0, a, b))
    for j in range(rings - 2):
        r0 = 1 + j * seg
        r1 = 1 + (j + 1) * seg
        for i in range(seg):
            a = r0 + i
            b = r0 + (i + 1) % seg
            c = r1 + (i + 1) % seg
            d = r1 + i
            faces.append((a, d, c))
            faces.append((a, c, b))
    last = 1 + (rings - 2) * seg
    bot = len(verts) - 1
    for i in range(seg):
        a = last + i
        b = last + (i + 1) % seg
        faces.append((a, bot, b))
    V = np.array(verts, dtype=np.float64)
    F = np.array(faces, dtype=np.int64)
    # verify winding: face normals should point outward
    vs = V[F[0]]
    n = np.cross(vs[1] - vs[0], vs[2] - vs[0])
    if n[2] < 0:
        F = F[:, ::-1].copy()
    return V, F


def instance_seeds(layout, params=None, depth=0.036, keep_mask=None):
    """Realize seed meshes directly (used for baked cutaways and variants)."""
    p = dict(DEFAULTS)
    if params:
        p.update(params)
    TV, TF = seed_template_arrays()
    pos = layout['pos'] - layout['nrm'] * (depth * 0.74)
    axis = layout['axis']
    nrm = layout['nrm']
    size = layout['size'] * float(p.get('seed_size', 1.0))
    n = len(pos)
    if keep_mask is None:
        keep_mask = np.ones(n, dtype=bool)
    idxs = np.nonzero(keep_mask)[0]
    all_v = []
    all_f = []
    base = 0
    for idx in idxs:
        z = axis[idx]
        x = norm(np.cross(nrm[idx], z))
        y = np.cross(z, x)
        M = np.stack([x, y, z], axis=1)  # columns
        verts = pos[idx] + (TV @ M.T) * size[idx]
        all_v.append(verts)
        all_f.append(TF + base)
        base += len(TV)
    if not all_v:
        return np.zeros((0, 3)), np.zeros((0, 4), dtype=np.int64)
    return np.concatenate(all_v, axis=0), np.concatenate(all_f, axis=0)


# ----------------------------------------------------------------------------
# mesh creation helpers
# ----------------------------------------------------------------------------
def mesh_from_arrays(name, verts, faces, smooth=True):
    mesh = bpy.data.meshes.new(name)
    faces_list = [tuple(int(x) for x in f) for f in faces]
    mesh.from_pydata(np.asarray(verts, dtype=float).tolist(), [], faces_list)
    mesh.update()
    if smooth:
        mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    return mesh


def set_point_attr(mesh, name, values, dtype='FLOAT'):
    attr = mesh.attributes.new(name=name, type=dtype, domain='POINT')
    if dtype == 'FLOAT':
        attr.data.foreach_set('value', np.asarray(values, dtype=np.float32).ravel())
    elif dtype == 'FLOAT_VECTOR':
        attr.data.foreach_set('vector', np.asarray(values, dtype=np.float32).ravel())
    elif dtype == 'FLOAT_COLOR':
        attr.data.foreach_set('color', np.asarray(values, dtype=np.float32).ravel())
    return attr


def full_body_arrays(surface, nu=256, nv=208, apply_dimple=False, layout=None):
    p = surface.p
    rings_v = 0.5 - 0.5 * np.cos(np.pi * np.arange(1, nv) / nv)  # v of interior rings
    us = np.linspace(0.0, 2 * np.pi, nu, endpoint=False)
    U, V = np.meshgrid(us, rings_v)  # (nv-1, nu)
    rings = surface.points(U, V)  # (nv-1, nu, 3)
    top = surface.points(0.0, 0.0)
    bot = surface.points(0.0, 1.0)
    verts = np.concatenate([top[None, :], rings.reshape(-1, 3), bot[None, :]], axis=0)
    body_v = np.concatenate([[0.0], V.ravel(), [1.0]])
    nr = nv - 1
    faces = []
    # top fan
    for i in range(nu):
        a = 1 + i
        b = 1 + (i + 1) % nu
        faces.append((0, a, b))
    # quads
    for j in range(nr - 1):
        r0 = 1 + j * nu
        r1 = 1 + (j + 1) * nu
        for i in range(nu):
            a = r0 + i
            b = r0 + (i + 1) % nu
            c = r1 + (i + 1) % nu
            d = r1 + i
            faces.append((a, d, c, b))  # outward: [A_i, B_i, B_next, A_next]
    # bottom fan
    last = 1 + (nr - 1) * nu
    bot_i = len(verts) - 1
    for i in range(nu):
        a = last + i
        b = last + (i + 1) % nu
        faces.append((a, bot_i, b))
    # analytic-ish normals from the surface frame at the grid vertices
    P_all, N_all, T_all = surface.frame(U, V)
    normals = np.concatenate([surface.frame(np.array(0.0), np.array(0.0))[1][None, :],
                              N_all.reshape(-1, 3),
                              surface.frame(np.array(0.0), np.array(1.0))[1][None, :]], axis=0)
    disp = np.zeros(len(verts))
    ao = np.zeros(len(verts))
    if layout is not None:
        disp, ao = dimple_field(verts, normals, layout, p['dimple_depth'])
        if apply_dimple:
            verts = verts + normals * disp[:, None]
    return dict(verts=verts, faces=faces, normals=normals, base_normals=normals.copy(),
                body_v=body_v, disp=disp, ao=ao)


def half_body_arrays(surface, side='back', cut_y=0.0, nu_h=150, nv=204, layout=None, apply_dimple=True):
    """Structured half berry + cut cap mesh. side='back' keeps y>=cut_y; 'front' keeps y<=cut_y."""
    p = surface.p
    assert side in ('back', 'front')
    rings_v = 0.5 - 0.5 * np.cos(np.pi * np.arange(1, nv) / nv)
    rows = []
    normals = []
    u_lr = []  # (u_left_endpoint, u_right_endpoint) at y=cut_y, for cap
    for v in rings_v:
        # find alpha so that y(alpha,v) = cut_y
        ay = float(p['bend_y']) * v ** 1.85
        # radius in y at u=pi/2 (approx); iterate with actual surface evaluation
        alpha = 0.0
        for _ in range(3):
            Ptest = surface.points(np.array(0.5 * np.pi), np.array(v))
            # effective ry at the cut plane (with asymmetry evaluated at endpoints)
            # evaluate y at u=alpha; solve scalar via sampling/bisection
            pass
        # robust bisection for y(u)=cut_y on u in [0, pi/2] (y monotonic there)
        lo, hi = 0.0, 0.5 * np.pi
        y_lo = float(surface.points(np.array(lo), np.array(v))[1])
        y_hi = float(surface.points(np.array(hi), np.array(v))[1])
        target = cut_y
        if (y_lo - target) * (y_hi - target) > 0:
            # entire ring is on one side; clamp to nearest side
            alpha = 0.0 if abs(y_lo - target) < abs(y_hi - target) else 0.5 * np.pi
        else:
            for _ in range(28):
                mid = 0.5 * (lo + hi)
                ym = float(surface.points(np.array(mid), np.array(v))[1])
                if (ym - target) * (y_hi - target) <= 0:
                    lo, hi = mid, hi
                    y_lo, y_hi = ym, y_hi
                else:
                    lo, hi = lo, mid
                    y_lo, y_hi = y_lo, ym
            alpha = 0.5 * (lo + hi)
        if side == 'back':
            u0, u1 = alpha, np.pi - alpha
        else:
            u0, u1 = np.pi - alpha, 2 * np.pi + alpha
        us = np.linspace(u0, u1, nu_h)
        P = surface.points(us, np.full_like(us, v))
        # force the boundary columns exactly onto the cut plane
        P[0, 1] = cut_y
        P[-1, 1] = cut_y
        rows.append(P)
        _, N, _ = surface.frame(us, np.full_like(us, v))
        normals.append(N)
        u_lr.append((P[0], P[-1]))
    rings = np.array(rows)  # (nv-1, nu_h, 3)
    nr = rings.shape[0]
    top = surface.points(0.0, 0.0)
    top[1] = cut_y
    bot = surface.points(0.0, 1.0)
    bot[1] = cut_y
    verts = np.concatenate([top[None, :], rings.reshape(-1, 3), bot[None, :]], axis=0)
    body_v = np.concatenate([[0.0], np.repeat(rings_v, nu_h), [1.0]])
    nrm = np.concatenate([surface.frame(np.array(0.0), np.array(0.0))[1][None, :],
                          np.array(normals).reshape(-1, 3),
                          surface.frame(np.array(0.0), np.array(1.0))[1][None, :]], axis=0)
    # reversals only matter for normals; winding below is explicit
    faces = []
    for i in range(nu_h - 1):
        a = 1 + i
        b = 1 + i + 1
        faces.append((0, a, b))
    for j in range(nr - 1):
        r0 = 1 + j * nu_h
        r1 = 1 + (j + 1) * nu_h
        for i in range(nu_h - 1):
            a = r0 + i
            b = r0 + i + 1
            c = r1 + i + 1
            d = r1 + i
            faces.append((a, d, c, b))
    last = 1 + (nr - 1) * nu_h
    bot_i = len(verts) - 1
    for i in range(nu_h - 1):
        a = last + i
        b = last + i + 1
        faces.append((a, bot_i, b))
    body_faces = faces
    disp = np.zeros(len(verts))
    ao = np.zeros(len(verts))
    if layout is not None:
        cseeds = layout['pos'] - layout['nrm'] * (float(p['dimple_depth']) * 0.74)
        near = np.abs(cseeds[:, 1] - cut_y) < 1.2  # only nearby seeds matter for these vertices
        sub = dict(pos=layout['pos'][near], radius=layout['radius'][near])
        disp, ao = dimple_field(verts, nrm, sub, p['dimple_depth'])
        if apply_dimple:
            verts = verts + nrm * disp[:, None]
    # ---------------- cut cap grid ----------------
    nk = 56
    topP = top.copy()
    botP = bot.copy()
    cap_verts = [topP]
    cap_uv = [(0.5, 0.0)]
    for j, v in enumerate(rings_v):
        L = u_lr[j][0].copy()
        R = u_lr[j][1].copy()
        L[1] = cut_y
        R[1] = cut_y
        # left endpoint is lower x; ensure ordering left->right
        if L[0] > R[0]:
            L, R = R, L
        for k in range(nk + 1):
            t = k / nk
            q = L * (1 - t) + R * t
            q[1] = cut_y
            cap_verts.append(q)
            cap_uv.append((t, v))
    cap_verts.append(botP)
    cap_uv.append((0.5, 1.0))
    cap_verts = np.array(cap_verts)
    cap_u = np.array([c[0] for c in cap_uv])
    cap_v = np.array([c[1] for c in cap_uv])
    cap_faces = []
    cap_mats = []
    rim_cols = 3  # outer columns per side get the glossy skin-edge material

    def add_cap_face(face, kmin, kmax):
        cap_faces.append(face)
        rim = (kmin < rim_cols) or (kmax > nk - rim_cols)
        cap_mats.append(2 if rim else 1)

    row_start = lambda j: 1 + j * (nk + 1)
    bot_cap = len(cap_verts) - 1
    for k in range(nk):
        tri = (0, row_start(0) + k, row_start(0) + k + 1) if side == 'back' else (0, row_start(0) + k + 1, row_start(0) + k)
        add_cap_face(tri, k, k + 1)
    for j in range(nr - 1):
        r0 = row_start(j)
        r1 = row_start(j + 1)
        for k in range(nk):
            quad = (r0 + k, r1 + k, r1 + k + 1, r0 + k + 1) if side == 'back' else (r0 + k, r0 + k + 1, r1 + k + 1, r1 + k)
            add_cap_face(quad, k, k + 1)
    rl = row_start(nr - 1)
    for k in range(nk):
        tri = (rl + k, bot_cap, rl + k + 1) if side == 'back' else (rl + k, rl + k + 1, bot_cap)
        add_cap_face(tri, k, k + 1)
    return dict(verts=verts, faces=body_faces, normals=nrm, body_v=body_v, disp=disp, ao=ao,
                cap_verts=cap_verts, cap_faces=cap_faces, cap_u=cap_u, cap_v=cap_v,
                cap_mats=np.array(cap_mats, dtype=np.int64))


# ----------------------------------------------------------------------------
# cutaway baker (no live modifiers, clean geometry)
# ----------------------------------------------------------------------------
def build_cut_half_mesh(name, surface, side='back', cut_y=0.0, layout=None,
                        with_cap=True, cut_materials=None, body_material=None,
                        calyx=None):
    """Create a mesh datablock for one half of a cut berry (body+seeds+cap)."""
    p = surface.p
    if layout is None:
        layout = seed_layout(surface, p)
    H = half_body_arrays(surface, side=side, cut_y=cut_y, layout=layout, apply_dimple=True)
    seed_center = layout['pos'] - layout['nrm'] * (float(p['dimple_depth']) * 0.74)
    margin = 0.072
    if side == 'back':
        keep = seed_center[:, 1] > (cut_y + margin)
    else:
        keep = seed_center[:, 1] < (cut_y - margin)
    # also skip seeds which would stick across the cut plane (account for seed half-length)
    if side == 'back':
        keep &= (seed_center[:, 1] - 0.047 * layout['size'] * float(p['seed_size'])) > cut_y
    else:
        keep &= (seed_center[:, 1] + 0.047 * layout['size'] * float(p['seed_size'])) < cut_y
    sv, sf = instance_seeds(layout, p, depth=float(p['dimple_depth']), keep_mask=keep)
    body_shift = 1 if body_material is not None else 0
    verts = [H['verts']]
    faces = [H['faces']]
    mat_idx = [np.zeros(len(H['faces']), dtype=np.int64)]
    attrs = [('body_v', H['body_v'], 'FLOAT')]
    attrs_ao = H['ao']
    offset = len(H['verts'])
    if len(sv):
        verts.append(sv)
        faces.append(sf + offset)
        mat_idx.append(np.full(len(sf), body_shift, dtype=np.int64))  # slot = seed
        offset += len(sv)
    # cap
    if with_cap:
        cv = H['cap_verts'].copy()
        # tiny micro-relief so the cut is not a mathematically flat plane (wet flesh)
        rng = np.random.default_rng(int(p['seed']) + 55)
        ncap = len(cv)
        amp = np.zeros(ncap)
        # push the interior very slightly outward toward the viewer, leaving rim untouched
        uu = H['cap_u']
        vv = H['cap_v']
        bulge = np.sin(np.pi * np.clip(uu, 0, 1)) * np.sin(np.pi * np.clip(vv, 0, 1)) ** 0.6
        bulge = np.where((uu < 0.06) | (uu > 0.94) | (vv < 0.02) | (vv > 0.98), 0.0, bulge)
        noise = rng.normal(0, 1, ncap) * 0.004 * bulge
        yoff = (0.018 * bulge + noise)
        if side == 'back':
            cv[:, 1] -= yoff
        else:
            cv[:, 1] += yoff
        cf = [tuple(int(i) + offset for i in fc) for fc in H['cap_faces']]
        cverts = cv
        cfaces = cf
        cverts_noise = None
    # assemble
    all_v = np.concatenate([v for v in verts], axis=0)
    all_f = []
    for part in faces:
        all_f.extend([tuple(int(x) for x in fc) for fc in part])
    all_m = np.concatenate([m for m in mat_idx], axis=0)
    if with_cap:
        all_v = np.concatenate([all_v, cverts], axis=0)
        all_f.extend([tuple(int(x) for x in fc) for fc in cfaces])
        # cap_mats are 1=flesh, 2=edge relative to the cut slots; shift when body occupies slot 0
        all_m = np.concatenate([all_m, H['cap_mats'] + body_shift], axis=0)
    mesh = mesh_from_arrays(name, all_v, all_f, smooth=True)
    # materials
    if body_material is not None:
        mesh.materials.append(body_material)
    if cut_materials is not None:
        # slot 1 = seed (if present), then cap flesh, cap edge
        mesh.materials.append(cut_materials.get('seed'))
        mesh.materials.append(cut_materials.get('flesh'))
        mesh.materials.append(cut_materials.get('edge'))
        # material indices: body 0, seeds 1, cap flesh 2, cap edge 3 (already encoded in H['cap_mats'])
    mesh.polygons.foreach_set('material_index', all_m.astype(np.int32))
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    # recompute normals properly
    mesh.update()
    # point attributes for body shading
    nb = len(H['verts'])
    total = len(all_v)
    bv = np.zeros(total); bv[:nb] = H['body_v']; bv[nb:nb + len(sv)] = 0.5
    ao = np.zeros(total); ao[:nb] = H['ao']
    set_point_attr(mesh, 'body_v', bv)
    set_point_attr(mesh, 'seed_ao', ao)
    cu = np.zeros(total); cvv = np.zeros(total)
    if with_cap:
        cu[-len(H['cap_verts']):] = H['cap_u']
        cvv[-len(H['cap_verts']):] = H['cap_v']
    set_point_attr(mesh, 'cap_u', cu)
    set_point_attr(mesh, 'cap_v', cvv)
    return mesh


# ============================================================================
# SHADER HELPERS
# ============================================================================
def _is_sock(x):
    return isinstance(x, bpy.types.NodeSocket)


class NB:
    """Tiny node-tree builder with implicit socket/value handling."""

    def __init__(self, tree):
        self.t = tree
        self._col = 0
        self._row = 0

    def new(self, type_, label=None, **props):
        n = self.t.nodes.new(type_)
        if label:
            n.label = label
            n.name = label
        n.location = (self._col * 220 - 1600, -self._row * 170 + 400)
        self._row += 1
        if self._row > 9:
            self._row = 0
            self._col += 1
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def inp(self, node, key, val):
        s = node.inputs[key]
        if _is_sock(val):
            self.t.links.new(val, s)
        else:
            if s.type == 'RGBA' and isinstance(val, (int, float)):
                val = (val, val, val, 1.0)
            if s.type == 'VECTOR' and isinstance(val, (int, float)):
                val = (val, val, val)
            s.default_value = val

    def out(self, src, dst):
        self.t.links.new(src, dst)

    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.new('ShaderNodeMath', operation=op, use_clamp=clamp)
        self.inp(n, 0, a)
        if b is not None:
            self.inp(n, 1, b)
        if c is not None:
            self.inp(n, 2, c)
        return n.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        n = self.new('ShaderNodeVectorMath', operation=op)
        self.inp(n, 0, a)
        if b is not None:
            self.inp(n, 1, b)
        if scale is not None:
            self.inp(n, 3, scale)
        if op in ('LENGTH', 'DISTANCE', 'DOT_PRODUCT'):
            return n.outputs[1]
        return n.outputs[0]

    def map(self, val, fmin, fmax, tmin=0.0, tmax=1.0, interp='LINEAR', clamp=True):
        n = self.new('ShaderNodeMapRange', interpolation_type=interp, clamp=clamp)
        self.inp(n, 0, val)
        self.inp(n, 1, fmin)
        self.inp(n, 2, fmax)
        self.inp(n, 3, tmin)
        self.inp(n, 4, tmax)
        return n.outputs[0]

    def mixc(self, fac, a, b, blend='MIX'):
        n = self.new('ShaderNodeMix', data_type='RGBA', blend_type=blend)
        self.inp(n, 0, fac)
        self.inp(n, 6, a)
        self.inp(n, 7, b)
        return n.outputs[2]

    def mixf(self, fac, a, b):
        n = self.new('ShaderNodeMix', data_type='FLOAT')
        self.inp(n, 0, fac)
        self.inp(n, 2, a)
        self.inp(n, 3, b)
        return n.outputs[0]

    def ramp(self, fac, stops, interp='LINEAR'):
        n = self.new('ShaderNodeValToRGB')
        cr = n.color_ramp
        cr.interpolation = interp
        els = cr.elements
        while len(els) > 1:
            els.remove(els[-1])
        els[0].position = stops[0][0]
        els[0].color = stops[0][1]
        for pos, col in stops[1:]:
            e = els.new(pos)
            e.color = col
        self.inp(n, 0, fac)
        return n.outputs[0]

    def noise(self, vec, scale, detail=3.0, rough=0.5, distortion=0.0, lac=2.0):
        n = self.new('ShaderNodeTexNoise', noise_dimensions='3D')
        if vec is not None:
            self.inp(n, 0, vec)
        self.inp(n, 2, scale)
        self.inp(n, 3, detail)
        self.inp(n, 4, rough)
        self.inp(n, 5, lac)
        self.inp(n, 8, distortion)
        return n.outputs[0]

    def atan2(self, y, x):
        n = self.new('ShaderNodeMath', operation='ARCTAN2')
        self.inp(n, 0, y)
        self.inp(n, 1, x)
        return n.outputs[0]

    def voronoi(self, vec, scale, feature='F1', randomness=1.0):
        n = self.new('ShaderNodeTexVoronoi', voronoi_dimensions='3D', feature=feature)
        self.inp(n, 0, vec)
        for nm, val in (('Scale', scale), ('Randomness', randomness)):
            s = n.inputs.get(nm)
            if s is not None and s.enabled:
                self.inp(n, nm, val)
        return n

    def attr(self, name, dtype='FLOAT'):
        n = self.new('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name=name)
        if dtype == 'VECTOR':
            return n.outputs[1]
        if dtype == 'COLOR':
            return n.outputs[0]
        return n.outputs[2]

    def texcoord(self, which='Object'):
        n = self.new('ShaderNodeTexCoord')
        return n.outputs[which]

    def separate(self, vec):
        n = self.new('ShaderNodeSeparateXYZ')
        self.inp(n, 0, vec)
        return n.outputs[0], n.outputs[1], n.outputs[2]

    def combine(self, x, y, z):
        n = self.new('ShaderNodeCombineXYZ')
        self.inp(n, 0, x)
        self.inp(n, 1, y)
        self.inp(n, 2, z)
        return n.outputs[0]

    def bump(self, height, strength=0.2, distance=0.02):
        n = self.new('ShaderNodeBump')
        self.inp(n, 0, strength)
        self.inp(n, 1, distance)
        self.inp(n, 2, height)
        return n.outputs[0]

    def principled(self, **vals):
        n = self.new('ShaderNodeBsdfPrincipled')
        for k, v in vals.items():
            self.inp(n, k, v)
        return n


def _new_material(name):
    mat = bpy.data.materials.get(name)
    if mat:
        bpy.data.materials.remove(mat)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    for n in list(tree.nodes):
        tree.nodes.remove(n)
    return mat, tree


def _finish_material(mat, tree, bsdf, bw):
    outn = bw.new('ShaderNodeOutputMaterial')
    bw.out(bsdf.outputs[0], outn.inputs[0])
    # a nicer even layout
    try:
        tree.nodes.update()
    except Exception:
        pass
    return mat


# ============================================================================
# MATERIALS
# ============================================================================
def make_berry_skin_material(name='Berry_Skin', ripeness=0.88):
    mat, tree = _new_material(name)
    b = NB(tree)
    obj = b.texcoord('Object')
    body_v = b.attr('body_v')
    ao = b.attr('seed_ao')
    n_big = b.noise(obj, 3.2, 4.0, 0.58, 0.25)
    n_med = b.noise(obj, 11.0, 3.0, 0.55, 0.15)
    n_fine = b.noise(obj, 78.0, 2.0, 0.55, 0.0)

    # --- ripeness gradient: tip colours first, shoulder stays green ----------
    red_base = b.math('MULTIPLY_ADD', body_v, 1.0, b.math('MULTIPLY_ADD', float(ripeness), 0.88, -0.88), clamp=True)
    red_base = b.math('DIVIDE', red_base, 0.86, clamp=True)
    red_noisy = b.math('MULTIPLY_ADD', b.math('SUBTRACT', n_big, 0.5), 0.10, red_base, clamp=True)
    # slight extra blush at the top shoulders when fully ripe
    blush = b.math('MULTIPLY', b.map(body_v, 0.02, 0.22, 0.0, 1.0, 'SMOOTHSTEP'), float(ripeness) * 0.055)

    col_ramp = b.ramp(b.math('ADD', red_noisy, blush, clamp=True), [
        (0.00, srgb(190, 183, 114)),
        (0.055, srgb(196, 176, 92)),
        (0.13, srgb(224, 136, 60)),
        (0.24, srgb(222, 74, 30)),
        (0.44, srgb(204, 28, 18)),
        (0.68, srgb(170, 11, 13)),
        (1.00, srgb(108, 6, 10)),
    ])
    # subtle mottling
    mott = b.ramp(n_med, [(0.25, (0.86, 0.86, 0.86, 1)), (0.75, (1.12, 1.08, 1.04, 1))])
    col_m = b.mixc(1.0, col_ramp, mott, 'MULTIPLY')
    # dimple occlusion / deeper red around seeds
    col_ao = b.mixc(b.math('MULTIPLY', ao, 0.60, clamp=True), col_m, srgb(92, 6, 9))
    # waxy bloom at the shoulder
    bloom_fac = b.math('MULTIPLY', b.map(body_v, 0.03, 0.20, 0.08, 0.0, 'SMOOTHSTEP'), 0.6)
    col_final = b.mixc(bloom_fac, col_ao, srgb(214, 203, 170))

    rough = b.math('MULTIPLY_ADD', n_med, 0.12, 0.25)
    rough = b.math('MULTIPLY_ADD', ao, 0.10, rough)
    rough = b.math('MAXIMUM', b.math('MINIMUM', rough, 0.55), 0.16)
    height = b.math('MULTIPLY_ADD', n_fine, 0.65, b.math('MULTIPLY', n_med, 0.35))
    normal = b.bump(height, 0.09, 0.012)
    bsdf = b.principled()
    b.inp(bsdf, 'Base Color', col_final)
    b.inp(bsdf, 'Roughness', rough)
    b.inp(bsdf, 'IOR', 1.46)
    b.inp(bsdf, 'Specular IOR Level', 0.55)
    b.inp(bsdf, 'Coat Weight', 0.42)
    b.inp(bsdf, 'Coat Roughness', 0.10)
    b.inp(bsdf, 'Subsurface Weight', 0.24)
    b.inp(bsdf, 'Subsurface Radius', (0.75, 0.10, 0.035))
    b.inp(bsdf, 'Subsurface Scale', 0.085)
    b.inp(bsdf, 'Subsurface Anisotropy', 0.25)
    b.inp(bsdf, 'Normal', normal)
    return _finish_material(mat, tree, bsdf, b)


def make_cut_flesh_material(name='Berry_CutFlesh'):
    mat, tree = _new_material(name)
    b = NB(tree)
    obj = b.texcoord('Object')
    ox, oy, oz = b.separate(obj)
    u = b.attr('cap_u')
    v = b.attr('cap_v')

    n_big = b.noise(obj, 2.6, 4.0, 0.60, 0.30)
    n_med = b.noise(obj, 8.5, 3.0, 0.56, 0.20)
    n_fine = b.noise(obj, 52.0, 2.0, 0.52, 0.0)
    n_warp = b.noise(obj, 4.6, 3.0, 0.62, 0.35)

    dxn = b.math('ABSOLUTE', b.math('MULTIPLY_ADD', u, 2.0, -1.0))  # 0 centre .. 1 edge
    wob = b.math('SUBTRACT', n_warp, 0.5)
    dxc = b.math('ABSOLUTE', b.math('ADD', dxn, b.math('MULTIPLY', wob, 0.055)))

    # ---------------- pale core (placenta) -----------------------------------
    core_a = b.map(v, 0.0, 0.085, 0.0, 1.0, 'SMOOTHSTEP')
    core_b = b.math('POWER', b.math('SUBTRACT', 1.0, b.map(v, 0.24, 0.992, 0.0, 1.0, 'SMOOTHSTEP'), clamp=True), 0.82)
    core_w = b.math('MULTIPLY_ADD', b.math('MULTIPLY', core_a, core_b), 0.300, b.math('MULTIPLY', b.math('POWER', b.math('SUBTRACT', 1.0, v, clamp=True), 0.55), 0.022))
    core_wn = b.math('MULTIPLY', core_w, b.math('MULTIPLY_ADD', wob, 0.30, 1.0))
    core_wn = b.math('MAXIMUM', core_wn, 0.007)
    dcore = b.math('SUBTRACT', dxc, core_wn)
    core_mask = b.math('SUBTRACT', 1.0, b.map(dcore, -0.018, 0.032, 0.0, 1.0, 'SMOOTHSTEP'), clamp=True)
    halo_mask = b.math('SUBTRACT', 1.0, b.map(dcore, 0.0, 0.16, 0.0, 1.0, 'SMOOTHSTEP'), clamp=True)
    # fibrous texture inside the core
    core_tex = b.ramp(n_warp, [(0.30, srgb(224, 206, 190)), (0.72, srgb(247, 233, 216))])

    # ---------------- radiating vascular rays --------------------------------
    # polar fan around the top-centre of the cut
    fx = b.math('MULTIPLY', dxc, 1.38)
    fz = b.math('SUBTRACT', v, 0.105)
    rr = b.math('SQRT', b.math('ADD', b.math('MULTIPLY', fx, fx), b.math('MULTIPLY', fz, fz)))
    theta = b.atan2(fx, fz)  # 0..pi/2 (down-right) .. pi (up-right) for dx>0

    def ray_layer(nrays, phase, lw, rmax_lo, rmax_hi, strength, r_start=0.015, r_fade=0.55):
        aa = b.math('MULTIPLY_ADD', theta, nrays / np.pi, phase)
        aa = b.math('MULTIPLY_ADD', wob, 0.55, aa)
        f = b.math('ABSOLUTE', b.math('SUBTRACT', b.math('FRACT', aa), 0.5))
        line = b.map(f, 0.5 - lw, 0.5 - lw * 0.22, 0.0, 1.0, 'SMOOTHSTEP')
        rid = b.math('FLOOR', aa)
        rnd = b.math('FRACT', b.math('MULTIPLY', b.math('SINE', b.math('MULTIPLY', rid, 12.9898)), 43758.5453))
        rlen = b.math('MULTIPLY_ADD', rnd, rmax_hi - rmax_lo, rmax_lo)
        radial = b.math('MULTIPLY', b.map(rr, b.math('MULTIPLY', rlen, r_fade), rlen, 1.0, 0.0, 'SMOOTHSTEP'), b.map(rr, r_start, r_start + 0.05, 0.0, 1.0, 'SMOOTHSTEP'))
        outside = b.map(dcore, -0.010, 0.045, 0.0, 1.0, 'SMOOTHSTEP')
        inner_mask = b.math('SUBTRACT', 1.0, b.map(dxn, 0.84, 0.975, 0.0, 1.0, 'SMOOTHSTEP'), clamp=True)
        return b.math('MULTIPLY', b.math('MULTIPLY', line, radial), b.math('MULTIPLY', outside, b.math('MULTIPLY', inner_mask, strength)), clamp=True)

    rays1 = ray_layer(17.0, 0.20, 0.060, 0.42, 0.96, 0.92)
    rays2 = ray_layer(27.0, 0.63, 0.032, 0.24, 0.70, 0.55)
    rays3 = ray_layer(11.0, 0.81, 0.095, 0.55, 1.02, 0.35)
    ray_mask = b.math('ADD', b.math('MAXIMUM', rays1, rays2), rays3, clamp=True)
    # slight ray amplitude variation
    ray_mask = b.math('MULTIPLY', ray_mask, b.math('MULTIPLY_ADD', n_warp, 0.45, 0.78), clamp=True)

    # ---------------- central seed cavity ------------------------------------
    cv_a = b.map(v, 0.282, 0.318, 0.0, 1.0, 'SMOOTHSTEP')
    cv_b = b.math('SUBTRACT', 1.0, b.map(v, 0.590, 0.632, 0.0, 1.0, 'SMOOTHSTEP'), clamp=True)
    cv_v = b.math('MULTIPLY', cv_a, cv_b)
    cv_sin = b.math('SINE', b.math('MULTIPLY', b.math('SUBTRACT', v, 0.282), np.pi / 0.350, clamp=True))
    cav_w = b.math('MULTIPLY', b.math('POWER', b.math('MAXIMUM', cv_sin, 0.0), 0.55), 0.058)
    cav_w = b.math('MULTIPLY', cav_w, b.math('MULTIPLY_ADD', wob, 0.65, 1.0))
    cav_w = b.math('MAXIMUM', cav_w, 0.004)
    cav_d = b.math('DIVIDE', b.math('ABSOLUTE', b.math('ADD', dxn, b.math('MULTIPLY', wob, 0.035))), cav_w)
    cav_mask = b.math('MULTIPLY', cv_v, b.math('SUBTRACT', 1.0, b.map(cav_d, 0.70, 1.12, 0.0, 1.0, 'SMOOTHSTEP'), clamp=True))
    # papery rim just around the slit
    cav_rim = b.math('MULTIPLY', cv_v, b.math('MULTIPLY', b.map(cav_d, 1.02, 1.22, 0.0, 1.0, 'SMOOTHSTEP'), b.map(cav_d, 1.22, 1.75, 1.0, 0.0, 'SMOOTHSTEP')))
    cav_col = b.ramp(b.math('MINIMUM', b.math('MULTIPLY', cav_d, 0.62), 1.0), [
        (0.00, srgb(28, 4, 8)),
        (0.45, srgb(62, 8, 11)),
        (0.80, srgb(118, 18, 16)),
        (1.00, srgb(172, 42, 28)),
    ])

    # ---------------- flesh colour + cells -----------------------------------
    ft = b.math('MULTIPLY_ADD', n_big, 0.26, b.math('ADD', b.math('MULTIPLY', dxn, 0.70), b.math('MULTIPLY', v, 0.26)), clamp=True)
    flesh = b.ramp(ft, [
        (0.00, srgb(240, 125, 62)),
        (0.22, srgb(235, 88, 42)),
        (0.50, srgb(221, 56, 27)),
        (0.78, srgb(190, 26, 18)),
        (1.00, srgb(132, 11, 13)),
    ])
    # tiny juicy cells / sugar specks (Voronoi F1 dots)
    cvx = b.combine(b.math('MULTIPLY', ox, 36.0), b.math('MULTIPLY', oz, 36.0), b.math('MULTIPLY', n_big, 1.3))
    vor = b.voronoi(cvx, 1.0, 'F1', 1.0)
    vd = vor.outputs[0]
    specks = b.math('SUBTRACT', 1.0, b.map(vd, 0.055, 0.135, 0.0, 1.0, 'SMOOTHSTEP'), clamp=True)
    speck_rand = b.math('MULTIPLY', b.map(n_med, 0.30, 0.72, 0.0, 1.0, 'SMOOTHSTEP'), 0.70)
    speck_fac = b.math('MULTIPLY', specks, speck_rand, clamp=True)
    flesh = b.mixc(speck_fac, flesh, srgb(248, 188, 126))
    # fine mottling
    flesh = b.mixc(b.math('MULTIPLY', b.math('ABSOLUTE', wob), 0.45, clamp=True), flesh, srgb(250, 150, 80))

    col = b.mixc(halo_mask, flesh, srgb(232, 158, 122))
    col = b.mixc(b.math('MULTIPLY', ray_mask, 0.92, clamp=True), col, srgb(248, 232, 215))
    col = b.mixc(b.math('MULTIPLY', core_mask, 0.95, clamp=True), col, core_tex)
    col = b.mixc(b.math('MULTIPLY', cav_rim, 0.65, clamp=True), col, srgb(225, 118, 92))
    col = b.mixc(cav_mask, col, cav_col)

    # ---------------- surface response ---------------------------------------
    rough = b.math('MULTIPLY_ADD', n_med, 0.10, 0.13)
    rough = b.math('MULTIPLY_ADD', cav_mask, 0.30, rough)
    rough = b.math('MULTIPLY_ADD', core_mask, 0.06, rough)
    rough = b.math('MAXIMUM', b.math('MINIMUM', rough, 0.72), 0.08)
    height = b.math('ADD', b.math('MULTIPLY', n_fine, 0.50), b.math('MULTIPLY', specks, 0.35))
    height = b.math('MULTIPLY_ADD', cav_mask, -0.8, height)
    normal = b.bump(height, 0.22, 0.022)
    bsdf = b.principled()
    b.inp(bsdf, 'Base Color', col)
    b.inp(bsdf, 'Roughness', rough)
    b.inp(bsdf, 'IOR', 1.42)
    b.inp(bsdf, 'Specular IOR Level', 0.62)
    b.inp(bsdf, 'Coat Weight', 0.55)
    b.inp(bsdf, 'Coat Roughness', 0.065)
    b.inp(bsdf, 'Subsurface Weight', 0.30)
    b.inp(bsdf, 'Subsurface Radius', (0.55, 0.07, 0.02))
    b.inp(bsdf, 'Subsurface Scale', 0.085)
    b.inp(bsdf, 'Subsurface Anisotropy', 0.15)
    b.inp(bsdf, 'Normal', normal)
    return _finish_material(mat, tree, bsdf, b)


def make_cut_edge_material(name='Berry_CutEdge'):
    mat, tree = _new_material(name)
    b = NB(tree)
    obj = b.texcoord('Object')
    v = b.attr('cap_v')
    n = b.noise(obj, 14.0, 2.0, 0.5, 0.1)
    col = b.ramp(v, [(0.0, srgb(226, 106, 50)), (0.25, srgb(222, 58, 28)), (0.65, srgb(192, 22, 18)), (1.0, srgb(138, 9, 12))])
    col = b.mixc(b.math('MULTIPLY', n, 0.30), col, srgb(240, 84, 44))
    rough = b.math('MULTIPLY_ADD', n, 0.12, 0.14)
    normal = b.bump(b.noise(obj, 55.0, 2.0, 0.5), 0.15, 0.02)
    bsdf = b.principled()
    b.inp(bsdf, 'Base Color', col)
    b.inp(bsdf, 'Roughness', rough)
    b.inp(bsdf, 'IOR', 1.44)
    b.inp(bsdf, 'Specular IOR Level', 0.62)
    b.inp(bsdf, 'Coat Weight', 0.60)
    b.inp(bsdf, 'Coat Roughness', 0.055)
    b.inp(bsdf, 'Subsurface Weight', 0.35)
    b.inp(bsdf, 'Subsurface Radius', (0.65, 0.07, 0.025))
    b.inp(bsdf, 'Subsurface Scale', 0.09)
    b.inp(bsdf, 'Normal', normal)
    return _finish_material(mat, tree, bsdf, b)


def make_seed_material(name='Seed'):
    mat, tree = _new_material(name)
    b = NB(tree)
    obj = b.texcoord('Object')
    n1 = b.noise(obj, 6.5, 3.0, 0.6, 0.25)
    n2 = b.noise(obj, 28.0, 2.0, 0.55, 0.0)
    f = b.math('MULTIPLY_ADD', n1, 0.65, b.math('MULTIPLY', n2, 0.35), clamp=True)
    col = b.ramp(f, [
        (0.22, srgb(186, 146, 62)),
        (0.42, srgb(162, 106, 40)),
        (0.62, srgb(132, 70, 26)),
        (0.85, srgb(96, 40, 18)),
    ])
    # tiny pale tip flecks
    col = b.mixc(b.math('MULTIPLY', b.map(n2, 0.62, 0.86, 0.0, 1.0, 'SMOOTHSTEP'), 0.35), col, srgb(226, 190, 112))
    rough = b.math('MULTIPLY_ADD', n2, 0.10, 0.20)
    normal = b.bump(b.math('ADD', b.math('MULTIPLY', n2, 0.6), b.math('MULTIPLY', n1, 0.4)), 0.20, 0.012)
    bsdf = b.principled()
    b.inp(bsdf, 'Base Color', col)
    b.inp(bsdf, 'Roughness', rough)
    b.inp(bsdf, 'IOR', 1.48)
    b.inp(bsdf, 'Specular IOR Level', 0.58)
    b.inp(bsdf, 'Coat Weight', 0.48)
    b.inp(bsdf, 'Coat Roughness', 0.11)
    b.inp(bsdf, 'Subsurface Weight', 0.08)
    b.inp(bsdf, 'Subsurface Radius', (0.28, 0.14, 0.04))
    b.inp(bsdf, 'Subsurface Scale', 0.03)
    b.inp(bsdf, 'Normal', normal)
    return _finish_material(mat, tree, bsdf, b)


def make_juice_material(name='Berry_Juice'):
    mat, tree = _new_material(name)
    b = NB(tree)
    bsdf = b.principled()
    b.inp(bsdf, 'Base Color', srgb(238, 54, 22))
    b.inp(bsdf, 'Roughness', 0.035)
    b.inp(bsdf, 'IOR', 1.34)
    b.inp(bsdf, 'Transmission Weight', 0.82)
    b.inp(bsdf, 'Specular IOR Level', 0.55)
    b.inp(bsdf, 'Coat Weight', 0.25)
    b.inp(bsdf, 'Coat Roughness', 0.02)
    b.inp(bsdf, 'Subsurface Weight', 0.15)
    b.inp(bsdf, 'Subsurface Radius', (0.8, 0.12, 0.04))
    b.inp(bsdf, 'Subsurface Scale', 0.03)
    return _finish_material(mat, tree, bsdf, b)


def make_calyx_material(name='Calyx'):
    mat, tree = _new_material(name)
    b = NB(tree)
    obj = b.texcoord('Object')
    uv = b.texcoord('UV')
    uu, vv, _ = b.separate(uv)
    n_big = b.noise(obj, 5.5, 3.0, 0.58, 0.18)
    n_fine = b.noise(obj, 42.0, 2.0, 0.5, 0.0)
    dcen = b.math('ABSOLUTE', b.math('MULTIPLY_ADD', uu, 2.0, -1.0))  # 0 midrib .. 1 margin

    base = b.ramp(b.math('MULTIPLY_ADD', n_big, 0.55, b.math('MULTIPLY', dcen, 0.35), clamp=True), [
        (0.00, srgb(28, 78, 22)),
        (0.35, srgb(62, 122, 32)),
        (0.68, srgb(104, 160, 48)),
        (1.00, srgb(150, 188, 72)),
    ])
    # veins: midrib + herringbone lateral veins
    mid = b.math('SUBTRACT', 1.0, b.map(dcen, 0.0, 0.085, 0.0, 1.0, 'SMOOTHSTEP'), clamp=True)
    lat_phase = b.math('MULTIPLY_ADD', vv, 9.0, b.math('MULTIPLY', dcen, 2.4))
    lat_f = b.math('ABSOLUTE', b.math('SUBTRACT', b.math('FRACT', lat_phase), 0.5))
    lat = b.map(lat_f, 0.39, 0.495, 0.0, 1.0, 'SMOOTHSTEP')
    lat = b.math('MULTIPLY', lat, b.math('MULTIPLY', b.map(dcen, 0.06, 0.22, 0.0, 1.0, 'SMOOTHSTEP'), b.map(dcen, 0.82, 1.0, 1.0, 0.25, 'SMOOTHSTEP')))
    vein = b.math('MULTIPLY', b.math('MAXIMUM', mid, b.math('MULTIPLY', lat, 0.70)), b.math('MULTIPLY_ADD', n_big, 0.45, 0.72), clamp=True)
    col = b.mixc(vein, base, srgb(176, 194, 104))
    # gentle dry tip warmth
    col = b.mixc(b.map(vv, 0.86, 1.0, 0.0, 1.0, 'SMOOTHSTEP'), col, srgb(126, 122, 54))
    rough = b.math('MULTIPLY_ADD', n_fine, 0.12, 0.40)
    normal = b.bump(b.math('ADD', b.math('MULTIPLY', n_fine, 0.55), b.math('MULTIPLY', vein, 0.45)), 0.22, 0.02)
    bsdf = b.principled()
    b.inp(bsdf, 'Base Color', col)
    b.inp(bsdf, 'Roughness', rough)
    b.inp(bsdf, 'IOR', 1.45)
    b.inp(bsdf, 'Specular IOR Level', 0.48)
    b.inp(bsdf, 'Coat Weight', 0.22)
    b.inp(bsdf, 'Coat Roughness', 0.22)
    b.inp(bsdf, 'Subsurface Weight', 0.20)
    b.inp(bsdf, 'Subsurface Radius', (0.20, 0.38, 0.06))
    b.inp(bsdf, 'Subsurface Scale', 0.055)
    b.inp(bsdf, 'Normal', normal)
    return _finish_material(mat, tree, bsdf, b)


def make_calyx_cut_material(name='Calyx_Cut'):
    mat, tree = _new_material(name)
    b = NB(tree)
    obj = b.texcoord('Object')
    n = b.noise(obj, 30.0, 2.0, 0.5, 0.0)
    col = b.ramp(n, [(0.25, srgb(164, 186, 96)), (0.75, srgb(208, 214, 136))])
    bsdf = b.principled()
    b.inp(bsdf, 'Base Color', col)
    b.inp(bsdf, 'Roughness', 0.52)
    b.inp(bsdf, 'Specular IOR Level', 0.4)
    b.inp(bsdf, 'Subsurface Weight', 0.12)
    b.inp(bsdf, 'Subsurface Radius', (0.25, 0.35, 0.08))
    b.inp(bsdf, 'Subsurface Scale', 0.03)
    return _finish_material(mat, tree, bsdf, b)


# ============================================================================
# CALYX (sepals, stem, crown)
# ============================================================================
def _tube_arrays(centers, radii, sides=14, cap_end=False, cap_start=False):
    """Tube along a polyline; returns verts, faces, uvs, mats."""
    centers = np.asarray(centers, dtype=float)
    n = len(centers)
    verts = []
    uvs = []
    for i in range(n):
        c = centers[i]
        if i == 0:
            t = centers[1] - centers[0]
        elif i == n - 1:
            t = centers[-1] - centers[-2]
        else:
            t = centers[i + 1] - centers[i - 1]
        t = t / max(np.linalg.norm(t), 1e-9)
        a = np.array([1.0, 0.0, 0.0])
        if abs(np.dot(a, t)) > 0.9:
            a = np.array([0.0, 1.0, 0.0])
        x = np.cross(t, a); x /= np.linalg.norm(x)
        y = np.cross(t, x)
        r = radii[i] if np.ndim(radii) else radii
        for s in range(sides):
            ph = 2 * np.pi * s / sides
            verts.append(c + x * (r * np.cos(ph)) + y * (r * np.sin(ph)))
            uvs.append((0.5, i / max(n - 1, 1)))
    faces = []
    mats = []
    for i in range(n - 1):
        r0 = i * sides
        r1 = (i + 1) * sides
        for s in range(sides):
            a = r0 + s
            b = r0 + (s + 1) % sides
            c = r1 + (s + 1) % sides
            d = r1 + s
            faces.append((a, b, c, d))
            mats.append(0)
    if cap_end:
        ci = len(verts)
        verts.append(centers[-1].copy())
        uvs.append((0.5, 1.0))
        last = (n - 1) * sides
        for s in range(sides):
            a = last + s
            b = last + (s + 1) % sides
            faces.append((a, b, ci))
            mats.append(1)
    if cap_start:
        ci = len(verts)
        verts.append(centers[0].copy())
        uvs.append((0.5, 0.0))
        for s in range(sides):
            a = (s + 1) % sides
            b = s
            faces.append((a, b, ci))
            mats.append(0)
    return np.array(verts), faces, np.array(uvs), np.array(mats)


def calyx_arrays(surface, params=None):
    p = dict(DEFAULTS)
    if params:
        p.update(params)
    rng = np.random.default_rng(int(p['seed']) + 707)
    cs = float(p['calyx_size'])
    nleaf = int(p['calyx_leaves'])
    zc = surface.z_attach
    all_v = []
    all_f = []
    all_uv = []
    all_m = []
    base_idx = 0

    def add(verts, faces, uvs, mats):
        nonlocal base_idx
        all_v.append(verts)
        all_f.extend([tuple(int(i) + base_idx for i in fc) for fc in faces])
        all_uv.append(uvs)
        all_m.extend(list(mats))
        base_idx += len(verts)

    # ---- sepals -------------------------------------------------------------
    def make_sepal(phi, L, W, alpha0, bend, cup, fold, ripple_ph, ns=24, nl=7):
        s = np.linspace(0.0, 1.0, ns)
        theta = alpha0 - bend * s ** 1.15
        rad = np.array([np.cos(phi), np.sin(phi), 0.0])
        up = np.array([0.0, 0.0, 1.0])
        tang = (-np.sin(phi), np.cos(phi), 0.0)
        tang = np.array(tang)
        # integrate spine
        d = (rad[None, :] * np.cos(theta)[:, None] + up[None, :] * np.sin(theta)[:, None]) * L
        step = np.diff(s)[:, None] * 0.5 * (d[:-1] + d[1:])
        spine = np.zeros((ns, 3))
        spine[0] = rad * 0.035 * cs + up * (0.02 * cs) + np.array([0.0, 0.0, zc])
        spine[1:] = spine[0] + np.cumsum(step, axis=0)
        shape = (np.clip(s, 0.0, 1.0) ** 0.44) * (np.clip(1.0 - s, 0.0, 1.0) ** 0.78)
        shape = shape / max(shape.max(), 1e-9)
        shape[-1] = 0.0
        w = W * shape
        n_up = -rad[None, :] * np.sin(theta)[:, None] + up[None, :] * np.cos(theta)[:, None]
        ts = np.linspace(-1.0, 1.0, 2 * nl + 1)
        verts = []
        uvs = []
        for i in range(ns):
            tw = 0.18 * (s[i] - 0.5) * np.sin(phi * 2.3 + ripple_ph)
            lat = tang * np.cos(tw) + n_up[i] * np.sin(tw)
            for t in ts:
                h = cup * (abs(t) ** 1.75) * w[i] - fold * np.exp(-(t / 0.19) ** 2) * w[i]
                h += 0.055 * w[i] * np.sin(s[i] * 10.5 + t * 2.2 + ripple_ph) * abs(t) ** 1.4
                p_ = spine[i] + lat * (t * w[i]) + n_up[i] * h
                verts.append(p_)
                uvs.append(((t + 1.0) * 0.5, s[i]))
        verts = np.array(verts)
        faces = []
        ncol = len(ts)
        for i in range(ns - 1):
            for j in range(ncol - 1):
                a = i * ncol + j
                b = i * ncol + j + 1
                c = (i + 1) * ncol + j + 1
                d_ = (i + 1) * ncol + j
                # upper surface should face up (+n_up): check orientation
                faces.append((a, d_, c, b))
        # orientation check using first quad
        fc = faces[0]
        nn = np.cross(verts[fc[1]] - verts[fc[0]], verts[fc[2]] - verts[fc[0]])
        if np.dot(nn, np.array([0.0, 0.0, 1.0])) < 0:
            faces = [tuple(reversed(f)) for f in faces]
        return verts, faces, np.array(uvs)

    # primary ring
    for k in range(nleaf):
        phi = 2 * np.pi * k / nleaf + rng.uniform(-0.16, 0.16) + 0.25
        L = rng.uniform(0.74, 1.02) * cs
        W = rng.uniform(0.165, 0.225) * cs
        alpha0 = np.radians(rng.uniform(30.0, 62.0))
        bend = np.radians(rng.uniform(55.0, 100.0))
        v, f, uv = make_sepal(phi, L, W, alpha0, bend, rng.uniform(0.28, 0.42), rng.uniform(0.30, 0.42), rng.uniform(0, 6.28))
        add(v, f, uv, [0] * len(f))
    # shorter alternating epicalyx leaves
    for k in range(nleaf):
        phi = 2 * np.pi * (k + 0.5) / nleaf + rng.uniform(-0.18, 0.18) + 0.25
        L = rng.uniform(0.46, 0.68) * cs
        W = rng.uniform(0.125, 0.175) * cs
        alpha0 = np.radians(rng.uniform(42.0, 70.0))
        bend = np.radians(rng.uniform(45.0, 90.0))
        v, f, uv = make_sepal(phi, L, W, alpha0, bend, rng.uniform(0.30, 0.44), rng.uniform(0.28, 0.40), rng.uniform(0, 6.28), ns=20, nl=6)
        add(v, f, uv, [0] * len(f))

    # ---- crown dome ---------------------------------------------------------
    cr = 0.155 * cs
    sides = 20
    rings = 5
    cv = []
    cuv = []
    cv.append((0.0, 0.0, zc + 0.075 * cs))
    cuv.append((0.5, 0.0))
    for j in range(1, rings + 1):
        th = 0.5 * np.pi * j / rings
        rr = cr * np.sin(th)
        zz = zc + 0.075 * cs * np.cos(th) - 0.055 * cs
        for s in range(sides):
            ph = 2 * np.pi * s / sides
            cv.append((rr * np.cos(ph), rr * np.sin(ph), zz))
            cuv.append((0.5, 0.12))
    cf = []
    for s in range(sides):
        cf.append((0, 1 + s, 1 + (s + 1) % sides))
    for j in range(rings - 1):
        r0 = 1 + j * sides
        r1 = 1 + (j + 1) * sides
        for s in range(sides):
            cf.append((r0 + s, r1 + s, r1 + (s + 1) % sides, r0 + (s + 1) % sides))
    add(np.array(cv), cf, np.array(cuv), [0] * len(cf))

    # ---- stem ---------------------------------------------------------------
    length = 0.55 * cs
    npts = 14
    tpar = np.linspace(0.0, 1.0, npts)
    lean_x = rng.uniform(-0.10, 0.10) * cs
    lean_y = rng.uniform(-0.07, 0.07) * cs
    curve_ph = rng.uniform(0, 6.28)
    centers = np.stack([
        lean_x * tpar ** 2 + 0.025 * np.sin(curve_ph + tpar * 2.2) * cs,
        lean_y * tpar ** 2 + 0.02 * np.cos(curve_ph + tpar * 1.8) * cs,
        zc - 0.01 * cs + length * tpar,
    ], axis=1)
    radii = 0.064 * cs * (1.0 + 0.30 * np.exp(-(tpar / 0.16) ** 2)) * (1.0 - 0.14 * tpar)
    sv, sf, suv, sm = _tube_arrays(centers, radii, sides=14, cap_end=True, cap_start=False)
    add(sv, sf, suv, sm)

    V = np.concatenate(all_v, axis=0)
    UV = np.concatenate(all_uv, axis=0)
    return dict(verts=V, faces=all_f, uv=UV, mats=np.array(all_m, dtype=np.int64))


def make_calyx_object(name, surface, params, calyx_mat, cut_mat, collection=None, parent=None):
    C = calyx_arrays(surface, params)
    mesh = mesh_from_arrays(name, C['verts'], C['faces'], smooth=True)
    mesh.materials.append(calyx_mat)
    mesh.materials.append(cut_mat)
    mesh.polygons.foreach_set('material_index', C['mats'].astype(np.int32))
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    uvl = mesh.uv_layers.new(name='UVMap')
    loops = np.zeros(len(mesh.loops), dtype=np.int64)
    mesh.loops.foreach_get('vertex_index', loops)
    uvl.data.foreach_set('uv', C['uv'][loops].astype(np.float32).ravel())
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    (collection or bpy.context.scene.collection).objects.link(obj)
    solid = obj.modifiers.new('Leaf thickness', 'SOLIDIFY')
    solid.thickness = 0.012
    solid.offset = 0.0
    if parent is not None:
        obj.parent = parent
    return obj


# ============================================================================
# GEOMETRY NODES (live dimples + seed instancing)
# ============================================================================
def _gmath(nodes, links, op, a, b=None, c=None, clamp=False):
    n = nodes.new('ShaderNodeMath')
    n.operation = op
    n.use_clamp = clamp
    for i, val in enumerate((a, b, c)):
        if val is None:
            continue
        if _is_sock(val):
            links.new(val, n.inputs[i])
        else:
            n.inputs[i].default_value = val
    return n.outputs[0]


def make_strawberry_gn(anchors_obj, seed_template_obj, name='Strawberry GN'):
    ng = bpy.data.node_groups.get(name)
    if ng is not None:
        bpy.data.node_groups.remove(ng)
    ng = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    iface = ng.interface
    iface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    s_depth = iface.new_socket('Dimple Depth', in_out='INPUT', socket_type='NodeSocketFloat')
    s_depth.default_value = 0.024
    s_depth.min_value = 0.0
    s_depth.max_value = 0.10
    s_rad = iface.new_socket('Dimple Radius', in_out='INPUT', socket_type='NodeSocketFloat')
    s_rad.default_value = 0.060
    s_rad.min_value = 0.03
    s_rad.max_value = 0.2
    s_scale = iface.new_socket('Seed Scale', in_out='INPUT', socket_type='NodeSocketFloat')
    s_scale.default_value = 1.0
    s_scale.min_value = 0.3
    s_scale.max_value = 2.0
    iface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')

    nodes, links = ng.nodes, ng.links
    gi = nodes.new('NodeGroupInput')
    go = nodes.new('NodeGroupOutput')
    gi.location = (-1000, 200)
    go.location = (900, 100)

    ainfo = nodes.new('GeometryNodeObjectInfo')
    ainfo.transform_space = 'ORIGINAL'
    ainfo.inputs['Object'].default_value = anchors_obj
    ainfo.inputs['As Instance'].default_value = False
    ainfo.location = (-1000, -80)
    ainfo.label = 'Seed anchors'

    sinfo = nodes.new('GeometryNodeObjectInfo')
    sinfo.transform_space = 'ORIGINAL'
    sinfo.inputs['Object'].default_value = seed_template_obj
    sinfo.inputs['As Instance'].default_value = False
    sinfo.location = (100, -500)
    sinfo.label = 'Seed template'

    # ---- body dimples --------------------------------------------------------
    prox = nodes.new('GeometryNodeProximity')
    prox.target_element = 'POINTS'
    prox.location = (-700, 60)
    links.new(ainfo.outputs['Geometry'], prox.inputs['Target'])
    d = prox.outputs['Distance']
    r = gi.outputs['Dimple Radius']
    depth = gi.outputs['Dimple Depth']
    x = _gmath(nodes, links, 'DIVIDE', d, r)
    x2 = _gmath(nodes, links, 'MULTIPLY', x, x)
    e1 = _gmath(nodes, links, 'EXPONENT', _gmath(nodes, links, 'MULTIPLY', x2, -1.0))
    yv = _gmath(nodes, links, 'DIVIDE', _gmath(nodes, links, 'SUBTRACT', x, 1.42), 0.58)
    e2 = _gmath(nodes, links, 'EXPONENT', _gmath(nodes, links, 'MULTIPLY', _gmath(nodes, links, 'MULTIPLY', yv, yv), -1.0))
    rim = _gmath(nodes, links, 'MULTIPLY', e2, 0.15)
    shape = _gmath(nodes, links, 'SUBTRACT', rim, e1)
    disp = _gmath(nodes, links, 'MULTIPLY', shape, depth)
    nrm = nodes.new('GeometryNodeInputNormal')
    nrm.location = (-700, -200)
    off = nodes.new('ShaderNodeVectorMath')
    off.operation = 'SCALE'
    links.new(nrm.outputs[0], off.inputs[0])
    links.new(disp, off.inputs[3])
    off.location = (-450, 30)
    setp = nodes.new('GeometryNodeSetPosition')
    setp.location = (-200, 160)
    links.new(gi.outputs['Geometry'], setp.inputs['Geometry'])
    links.new(off.outputs[0], setp.inputs['Offset'])

    # ---- seeds ---------------------------------------------------------------
    nrm_attr = nodes.new('GeometryNodeInputNamedAttribute')
    nrm_attr.data_type = 'FLOAT_VECTOR'
    nrm_attr.inputs['Name'].default_value = 'nrm'
    nrm_attr.location = (-700, -430)
    seed_off = nodes.new('ShaderNodeVectorMath')
    seed_off.operation = 'SCALE'
    links.new(nrm_attr.outputs[0], seed_off.inputs[0])
    links.new(_gmath(nodes, links, 'MULTIPLY', depth, -0.74), seed_off.inputs[3])
    seed_off.location = (-450, -430)
    setpa = nodes.new('GeometryNodeSetPosition')
    setpa.location = (-200, -280)
    links.new(ainfo.outputs['Geometry'], setpa.inputs['Geometry'])
    links.new(seed_off.outputs[0], setpa.inputs['Offset'])

    axis_attr = nodes.new('GeometryNodeInputNamedAttribute')
    axis_attr.data_type = 'FLOAT_VECTOR'
    axis_attr.inputs['Name'].default_value = 'axis'
    axis_attr.location = (-700, -650)
    align = nodes.new('FunctionNodeAlignEulerToVector')
    align.axis = 'Z'
    align.pivot_axis = 'AUTO'
    align.location = (-450, -650)
    links.new(axis_attr.outputs[0], align.inputs[2])

    size_attr = nodes.new('GeometryNodeInputNamedAttribute')
    size_attr.data_type = 'FLOAT'
    size_attr.inputs['Name'].default_value = 'size'
    size_attr.location = (-700, -850)
    scl = _gmath(nodes, links, 'MULTIPLY', size_attr.outputs[0], gi.outputs['Seed Scale'])

    inst = nodes.new('GeometryNodeInstanceOnPoints')
    inst.location = (100, -250)
    links.new(setpa.outputs[0], inst.inputs['Points'])
    links.new(sinfo.outputs['Geometry'], inst.inputs['Instance'])
    links.new(align.outputs[0], inst.inputs['Rotation'])
    links.new(scl, inst.inputs['Scale'])
    realize = nodes.new('GeometryNodeRealizeInstances')
    realize.location = (340, -250)
    links.new(inst.outputs[0], realize.inputs[0])

    join = nodes.new('GeometryNodeJoinGeometry')
    join.location = (580, 60)
    links.new(setp.outputs[0], join.inputs[0])
    links.new(realize.outputs[0], join.inputs[0])
    links.new(join.outputs[0], go.inputs[0])

    # store identifiers for modifier setup
    ng['_strawberry_inputs'] = {
        'Dimple Depth': s_depth.identifier,
        'Dimple Radius': s_rad.identifier,
        'Seed Scale': s_scale.identifier,
    }
    return ng


def set_gn_input(mod, identifier, value):
    """5.2+ API: getattr(mod.properties.inputs, identifier).value."""
    try:
        getattr(mod.properties.inputs, identifier).value = value
        return True
    except Exception:
        try:
            mod[identifier] = value
            return True
        except Exception:
            return False


# ============================================================================
# HIGH-LEVEL OBJECT BUILDERS
# ============================================================================
def _link(obj, collection):
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def _ensure_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        if parent is not None:
            parent.children.link(col)
        else:
            bpy.context.scene.collection.children.link(col)
    return col


def build_material_set(tag='Hero', ripeness=0.88):
    """Shared materials plus a per-tag skin material with the chosen ripeness."""
    def shared(name, fn):
        m = bpy.data.materials.get(name)
        if m is None:
            m = fn(name)
        return m
    return {
        'skin': make_berry_skin_material('Berry_Skin_' + tag, ripeness),
        'seed': shared('Berry_Seed', make_seed_material),
        'flesh': shared('Berry_CutFlesh', make_cut_flesh_material),
        'edge': shared('Berry_CutEdge', make_cut_edge_material),
        'juice': shared('Berry_Juice', make_juice_material),
        'calyx': shared('Berry_Calyx', make_calyx_material),
        'calyx_cut': shared('Berry_CalyxCut', make_calyx_cut_material),
    }


def make_seed_helpers(tag, layout, seed_mat, collection, params):
    """Template seed mesh + point cloud of seed anchors, hidden from render."""
    TV, TF = seed_template_arrays()
    tmesh = mesh_from_arrays('SeedTemplate_' + tag, TV, TF, smooth=True)
    tmesh.materials.append(seed_mat)
    tobj = bpy.data.objects.new('SeedTemplate_' + tag, tmesh)
    _link(tobj, collection)
    tobj.hide_render = True
    tobj.hide_viewport = True
    tobj.hide_set(True)
    # anchors
    amesh = bpy.data.meshes.new('SeedAnchors_' + tag)
    amesh.from_pydata(np.asarray(layout['pos'], dtype=float).tolist(), [], [])
    amesh.update()
    set_point_attr(amesh, 'nrm', layout['nrm'], 'FLOAT_VECTOR')
    set_point_attr(amesh, 'axis', layout['axis'], 'FLOAT_VECTOR')
    set_point_attr(amesh, 'size', layout['size'], 'FLOAT')
    aobj = bpy.data.objects.new('SeedAnchors_' + tag, amesh)
    _link(aobj, collection)
    aobj.hide_render = True
    aobj.hide_viewport = True
    aobj.hide_set(True)
    return tobj, aobj


def make_whole_berry(name, params, collection, mats, helpers_collection=None,
                     nu=240, nv=196, add_calyx=True):
    """Live procedural berry: base mesh + Geometry Nodes modifiers + calyx."""
    p = dict(DEFAULTS)
    p.update(params or {})
    surface = BerrySurface(p)
    layout = seed_layout(surface, p)
    hcol = helpers_collection or collection
    tobj, aobj = make_seed_helpers(name, layout, mats['seed'], hcol, p)
    B = full_body_arrays(surface, nu=nu, nv=nv, layout=layout, apply_dimple=False)
    mesh = mesh_from_arrays(name + '_Mesh', B['verts'], B['faces'], smooth=True)
    set_point_attr(mesh, 'body_v', B['body_v'])
    set_point_attr(mesh, 'seed_ao', B['ao'])
    mesh.materials.append(mats['skin'])
    obj = bpy.data.objects.new(name, mesh)
    _link(obj, collection)
    ng = make_strawberry_gn(aobj, tobj, name='Strawberry GN ' + name)
    mod = obj.modifiers.new('Strawberry GN', 'NODES')
    mod.node_group = ng
    ids = ng['_strawberry_inputs']
    set_gn_input(mod, ids['Dimple Depth'], float(p['dimple_depth']))
    set_gn_input(mod, ids['Dimple Radius'], float(p['dimple_radius']))
    set_gn_input(mod, ids['Seed Scale'], float(p['seed_size']))
    obj['berry_params'] = __import__('json').dumps(p)
    obj['berry_kind'] = 'whole'
    cal_obj = None
    if add_calyx:
        cal_obj = make_calyx_object(name + '_Calyx', surface, p, mats['calyx'], mats['calyx_cut'],
                                    collection=collection, parent=obj)
    return dict(root=obj, body=obj, calyx=cal_obj, surface=surface, layout=layout,
                anchor_obj=aobj, template_obj=tobj, mod=mod, params=p)


def _juice_drops_arrays(surface, cut_y, side, rng, n=14, bulge=0.018):
    """Small glossy juice beads sitting on the cut face (camera-facing side)."""
    verts = []
    faces = []
    # positions in cut coordinates (u in 0..1 across the section, v in 0..1 down)
    # avoid core, cavity and the outer rim
    placed = []
    tries = 0
    while len(placed) < n and tries < 400:
        tries += 1
        v = rng.uniform(0.12, 0.90)
        u = rng.uniform(0.16, 0.84)
        dxn = abs(2 * u - 1)
        if dxn < 0.34 or dxn > 0.86:
            continue
        if 0.24 < v < 0.66 and dxn < 0.13:
            continue
        if any((u - pu) ** 2 + ((v - pv) * 1.5) ** 2 < 0.006 for pu, pv in placed):
            continue
        placed.append((u, v))
    ns, nr = 10, 6
    for (u, v) in placed:
        # locate row z and left/right boundary from the surface: interpolate by v
        # approximate local width via the body points at y ~ cut plane
        prof = surface.profile(np.array(v))
        half_w = surface.width * 0.5 * float(prof) * np.sqrt(max(1.0 - (2 * min(u, 1 - u) - 1.0) ** 4, 0.05))
        # exact-ish x from the cut boundary: find x where surface crosses y=cut at this v, then lerp
        lo, hi = 0.0, 0.5 * np.pi
        for _ in range(24):
            mid = 0.5 * (lo + hi)
            y = float(surface.points(np.array(mid), np.array(v))[1])
            if y < cut_y:
                lo = mid
            else:
                hi = mid
        xb = float(surface.points(np.array(0.5 * (lo + hi)), np.array(v))[0])
        xc = surface.axis_xy(np.array(v))[0] * 0.6
        x = xc + (u - 0.5) * 2.0 * xb
        z = surface.z_top - surface.height * v - surface.top_dent * np.exp(-(v / 0.086) ** 2)
        rad = float(rng.uniform(0.006, 0.012))
        # cap micro-relief bulge is zero at the rim, so follow the actual cap height
        cap_bulge = bulge * np.sin(np.pi * np.clip(u, 0, 1)) * np.sin(np.pi * np.clip(v, 0, 1)) ** 0.6
        y0 = cut_y + (-1.0 if side == 'back' else 1.0) * (cap_bulge + rad * 0.20)
        base = len(verts)
        # flattened ellipsoid (flattened along Y, the cut normal)
        for j in range(nr + 1):
            th = np.pi * j / nr
            for i in range(ns):
                ph = 2 * np.pi * i / ns
                px = rad * np.sin(th) * np.cos(ph)
                pz = rad * np.sin(th) * np.sin(ph) * rng.uniform(0.9, 1.1)
                py = rad * 0.42 * np.cos(th)
                verts.append((x + px, y0 + py, z + pz))
        for j in range(nr):
            for i in range(ns):
                a = base + j * ns + i
                b = base + j * ns + (i + 1) % ns
                c = base + (j + 1) * ns + (i + 1) % ns
                d = base + (j + 1) * ns + i
                faces.append((a, d, c, b))
    if not verts:
        return np.zeros((0, 3)), []
    V = np.array(verts)
    # fix winding: all faces should point toward the viewer (-Y for back half)
    out_faces = []
    want = -1.0 if side == 'back' else 1.0
    for f in faces:
        a, b, c = V[f[0]], V[f[1]], V[f[2]]
        nrm = np.cross(b - a, c - a)
        out_faces.append(f if nrm[1] * want > 0 else tuple(reversed(f)))
    return V, out_faces


def make_cut_seeds_mesh(name, surface, params, cut_y, side, seed_mat):
    """Seeds sitting inside the central cavity of the cut face."""
    rng = np.random.default_rng(int(params['seed']) + 909)
    TV, TF = seed_template_arrays()
    verts = []
    faces = []
    base = 0
    # seed positions along v at the slit
    us = [0.355, 0.398, 0.440, 0.482, 0.524, 0.566]
    for i, v in enumerate(us):
        vv = v + rng.uniform(-0.012, 0.012)
        z = surface.z_top - surface.height * vv - surface.top_dent * np.exp(-(vv / 0.086) ** 2)
        xc = surface.axis_xy(np.array(vv))[0] * 0.65 + rng.uniform(-0.017, 0.017)
        sc = rng.uniform(0.85, 1.18) * float(params.get('seed_size', 1.0))
        ang = rng.uniform(-0.35, 0.35) + (0.20 if i % 2 else -0.15)
        ca, sa = math.cos(ang), math.sin(ang)
        R = np.array([[ca, 0, sa], [0, 1, 0], [-sa, 0, ca]])
        y0 = cut_y + (-1.0 if side == 'back' else 1.0) * 0.0015
        pos = np.array([xc, y0, z])
        v_ = pos + (TV * sc) @ R.T
        verts.append(v_)
        faces.extend([tuple(j + base for j in fc) for fc in TF.tolist()])
        base += len(TV)
    V = np.concatenate(verts, axis=0)
    mesh = mesh_from_arrays(name, V, faces, smooth=True)
    mesh.materials.append(seed_mat)
    mesh.update()
    return mesh


def make_cut_half(name, params, side, collection, mats, helpers_collection=None,
                  add_calyx=True, with_jseed=True, with_juice=True, parent=None):
    """Baked cutaway half: body + side seeds + cap (flesh/edge) + cavity seeds + juice."""
    p = dict(DEFAULTS)
    p.update(params or {})
    surface = BerrySurface(p)
    layout = seed_layout(surface, p)
    cut_mats = {'seed': mats['seed'], 'flesh': mats['flesh'], 'edge': mats['edge']}
    mesh = build_cut_half_mesh(name + '_Mesh', surface, side=side, cut_y=0.0, layout=layout,
                               with_cap=True, cut_materials=cut_mats, body_material=mats['skin'])
    obj = bpy.data.objects.new(name, mesh)
    _link(obj, collection)
    obj['berry_params'] = __import__('json').dumps(p)
    obj['berry_kind'] = 'cut_' + side
    children = []
    if with_jseed:
        smesh = make_cut_seeds_mesh(name + '_CavitySeeds', surface, p, 0.0, side, mats['seed'])
        sobj = bpy.data.objects.new(name + '_CavitySeeds', smesh)
        _link(sobj, collection)
        sobj.parent = parent or obj
        children.append(sobj)
    if with_juice:
        rng = np.random.default_rng(int(p['seed']) + 1234)
        V, F = _juice_drops_arrays(surface, 0.0, side, rng, n=12)
        if len(V):
            jmesh = mesh_from_arrays(name + '_Juice', V, F, smooth=True)
            jmesh.materials.append(mats['juice'])
            jmesh.update()
            jobj = bpy.data.objects.new(name + '_Juice', jmesh)
            _link(jobj, collection)
            jobj.parent = parent or obj
            children.append(jobj)
    cal_obj = None
    if add_calyx and side == 'back':
        cal_obj = make_calyx_object(name + '_Calyx', surface, p, mats['calyx'], mats['calyx_cut'],
                                    collection=collection, parent=parent or obj)
    return dict(root=obj, body=obj, calyx=cal_obj, children=children, surface=surface,
                layout=layout, params=p)
