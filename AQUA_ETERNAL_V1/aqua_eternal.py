# -*- coding: utf-8 -*-
"""AQUA ETERNAL 永恆之藍 ── Blender / Cycles 珠寶商品攝影場景（AQUA_ETERNAL_V1）

平常請直接雙擊一鍵啟動檔；以下為手動指令（全部在 -- 之後）：
  build                 建立 AQUA_ETERNAL_V1.blend（已存在則略過，--rebuild 重建並自動備份）
  still                 渲染五個鏡位（--quality preview|final、--cams 1,2,5、--force）
  turntable             360° 序列圖 + 網頁檢視器（中斷後再執行會接續）
  open                  載入側邊面板「AQUA ETERNAL」（搭配 .blend 開啟 Blender 視窗）
例：blender -b --factory-startup -P aqua_eternal.py -- still --quality preview

也可在 Blender「Scripting」分頁開啟本檔按 ▶，會在目前檔案新增一個獨立場景（再按一次＝以新參數重建該場景）。
尺寸單位為公釐、模型為真實尺寸（1 Blender 單位 = 1 公尺），所以光圈與焦距就是實際相機數值。
"""
import argparse
import itertools
import math
import os
import re
import shutil
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

# ═════════════════════════════ 1. 可調參數 ═════════════════════════════
CFG = {
    # 海藍寶：祖母綠式切割，共 57 個切面（桌面 1 + 冠部 24 + 腰圍 8 + 亭部 24）
    "gem_length": 20.0, "gem_width": 15.0, "gem_girdle": 0.45,
    "gem_corner": 0.2133,                   # 四角切角占寬度的比例
    "gem_crown": ((0.85, 44.0), (0.90, 36.0), (1.00, 27.0)),      # 由腰圍往桌面：(水平寬度, 角度)
    "gem_pavilion": ((2.30, 53.0), (2.60, 48.0), (2.60, 43.0)),   # 由腰圍往底尖；水平寬度以寶石寬 15 mm 為準，其他尺寸等比縮放
    "gem_edge": 0.03,                       # 稜線微倒角，近拍時產生銳利閃線
    "gem_ior": 1.577,                       # 綠柱石折射率
    "gem_fire": 0.0, "gem_abbe": 60.0,      # 色散火光 0–1（需 Blender 5.3+；海藍寶色散極低，開啟後雜訊大增、取樣需數倍）
    "gem_transmit": (0.34, 0.74, 0.955),     # 色彩吸收：光走 10 mm 後剩餘的 R、G、B 比例

    # 鉑金鑲座與項鍊
    "prong_r": 0.60, "rail_r": 0.50,
    "link_len": 3.0, "link_width": 2.1, "link_wire": 0.44, "link_slack": 0.04,
    "necklace_len": 450.0,                  # 項鍊總長（18 吋）
    "hook_x": 60.0, "hook_r": 2.0,          # 頂部掛點（在畫面外）

    # 珠寶盒
    "box_size": 70.0, "box_h": 26.0, "lid_h": 13.0, "lid_open": 110.0,
    "box_pos": (92.0, 42.0), "box_yaw": -18.0, "plinth_h": 5.0,
    "pile_density": 80.0, "pile_len": 0.55,  # 絲絨：每平方毫米絨毛根數、長度（顯存不足時調低密度）
    "brand_en": "AQUA ETERNAL", "brand_zh": "永恆之藍",      # LOGO 文字；字型檔放在 assets/fonts
    "font_en": "Cinzel-Medium.ttf", "font_zh": "AquaEternalSerifTC-Subset.ttf",

    # 水面
    "gem_gap": 8.0,                         # 寶石底端離水面
    "ripple_h": 0.16, "ripple_len": 13.0, "ripple_fade": 60.0, "swell_h": 0.10,
    "water_depth": 14.0,

    # 動畫：影格 1–5 = 五個鏡位；101 起為 360° 旋轉（無縫循環）
    "spin_start": 101, "spin_frames": 120, "fps": 24,
}

# 五組鏡位 + 360 專用：名稱、標籤、位置(mm)、瞄準點(mm)、焦距(mm)、光圈 f/、對焦物件
CAMERAS = {
    1: ("CAM_01_HERO", "商品全景", (-60, -610, 92), (36, 10, 45), 85, 16, "FOCUS_GEM"),
    2: ("CAM_02_MACRO", "寶石微距", (36, -178, 40), (0, -3, 19), 100, 22, "FOCUS_GEM"),
    3: ("CAM_03_45DEG", "45度", (-232, -232, 86), (8, 8, 31), 108, 20, "FOCUS_GEM"),
    4: ("CAM_04_SIDE", "側面", (-190, -8, 31), (0, 1, 20.5), 100, 20, "FOCUS_GEM"),
    5: ("CAM_05_BOX", "珠寶盒特寫", (152, -300, 126), (92, 60, 61), 88, 13, "CTRL_LOGO"),
    6: ("CAM_360", "360環繞", (0, -330, 58), (0, 0, 23.5), 120, 22, "AIM_360"),
}

QUALITY = {
    #          解析度          取樣上限   雜訊門檻
    "preview": ((1280, 720), 128, 0.05),
    "final": ((3840, 2160), 1024, 0.01),
    "spin": ((1920, 1080), 384, 0.02),
}

COLLECTIONS = ("01_寶石 Gem", "02_鑲座 Setting", "03_項鍊 Chain", "04_吊架 Hanger", "05_珠寶盒 Box",
               "06_水面 Water", "07_攝影棚 Studio", "08_燈光 Lights", "09_攝影機 Cameras", "10_控制器 Rig")
PROJECT = "AQUA_ETERNAL_V1"
MM = 0.001


def project_root():
    here = globals().get("__file__") or ""
    if not os.path.isfile(here):                       # 從 Blender 文字編輯器執行
        for t in bpy.data.texts:
            if t.filepath and t.name.startswith("aqua_eternal"):
                here = bpy.path.abspath(t.filepath)
    return Path(here).resolve().parent if here else Path.cwd()


STATUS = [""]                                                               # 進度列前面顯示的文字
ROOT = project_root()
ASSETS, OUTPUT, BLEND = ROOT / "assets", ROOT / "output", ROOT / f"{PROJECT}.blend"


def log(msg):
    print(f"[AQUA] {msg}", flush=True)


# ═════════════════════════════ 2. 幾何工具（公釐） ═════════════════════════════
def convex_from_planes(normals, dists):
    """由切割平面 n·p ≤ d 求凸多面體 —— 等同寶石研磨，每一刀一個絕對平整的切面。"""
    n, d = np.asarray(normals, float), np.asarray(dists, float)
    tri = np.array(list(itertools.combinations(range(len(n)), 3)))
    a, b = n[tri], d[tri]
    ok = np.abs(np.linalg.det(a)) > 1e-8
    p = np.linalg.solve(a[ok], b[ok][..., None])[..., 0]
    p = p[(p @ n.T <= d + 1e-6).all(axis=1)]
    pts = []
    for q in p:
        if not any(np.abs(q - r).max() < 1e-4 for r in pts):
            pts.append(q)
    pts, faces = np.array(pts), []
    for ni, di in zip(n, d):
        on = np.where(np.abs(pts @ ni - di) < 1e-4)[0]
        if len(on) < 3:
            continue
        c = pts[on].mean(axis=0)
        u = pts[on[0]] - c
        u /= np.linalg.norm(u)
        v = np.cross(ni, u)
        faces.append(on[np.argsort(np.arctan2((pts[on] - c) @ v, (pts[on] - c) @ u))].tolist())
    return pts, faces


def tube(path, radius, closed=False, seg=16, cap=5):
    """沿路徑掃出圓線（鍊節、爪、環、支架共用），開口端以半球收尾。"""
    p = np.asarray(path, float)
    n = len(p)
    r = np.broadcast_to(np.asarray(radius, float), (n,)).copy()
    t = np.roll(p, -1, 0) - np.roll(p, 1, 0) if closed else np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    nor = np.empty_like(p)
    nor[0] = np.cross(t[0], np.eye(3)[np.argmin(np.abs(t[0]))])
    for i in range(n):                                  # 平行傳輸，避免扭轉
        v = nor[max(i - 1, 0)]
        v = v - t[i] * (v @ t[i])
        nor[i] = v / np.linalg.norm(v)
    rings = [(p[i], r[i], t[i], nor[i]) for i in range(n)]
    if not closed:
        ang = [math.pi / 2 * k / cap for k in range(1, cap)]
        head = [(p[0] - t[0] * r[0] * math.sin(a), r[0] * math.cos(a), t[0], nor[0]) for a in reversed(ang)]
        tail = [(p[-1] + t[-1] * r[-1] * math.sin(a), r[-1] * math.cos(a), t[-1], nor[-1]) for a in ang]
        rings = head + rings + tail
    phi = np.arange(seg) * 2 * math.pi / seg
    verts = np.concatenate([c + rr * (np.outer(np.cos(phi), nn) + np.outer(np.sin(phi), np.cross(tt, nn)))
                            for c, rr, tt, nn in rings])
    m, faces = len(rings), []
    for i in range(m if closed else m - 1):
        a, b = i * seg, (i + 1) % m * seg
        faces += [(a + j, a + (j + 1) % seg, b + (j + 1) % seg, b + j) for j in range(seg)]
    if not closed:
        k = len(verts)
        verts = np.vstack([verts, p[0] - t[0] * r[0], p[-1] + t[-1] * r[-1]])
        faces += [(k, (j + 1) % seg, j) for j in range(seg)]
        e = (m - 1) * seg
        faces += [(k + 1, e + j, e + (j + 1) % seg) for j in range(seg)]
    return verts, faces


def loft(loops, close_ends=True):
    """把同點數的輪廓逐層連成實體（盒身、盒蓋、軟墊、底座共用）。"""
    s, verts, faces = len(loops[0]), np.concatenate(loops), []
    for i in range(len(loops) - 1):
        a, b = i * s, (i + 1) * s
        faces += [(a + j, a + (j + 1) % s, b + (j + 1) % s, b + j) for j in range(s)]
    if close_ends:
        faces.append(tuple(reversed(range(s))))
        faces.append(tuple(range((len(loops) - 1) * s, len(loops) * s)))
    return verts, faces


def rounded_rect(w, d, r, z, seg=10):
    r = max(min(r, w / 2 - 0.01, d / 2 - 0.01), 0.05)
    out = []
    for cx, cy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            out.append((cx * (w / 2 - r) + r * math.cos(a), cy * (d / 2 - r) + r * math.sin(a), z))
    return np.array(out)


def circle(r, z, seg=128):
    a = np.arange(seg) * 2 * math.pi / seg
    return np.column_stack([r * np.cos(a), r * np.sin(a), np.full(seg, z)])


def smooth_path(pts, step=0.15):
    """Catmull-Rom 平滑並等距取樣。"""
    p = np.asarray(pts, float)
    q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(q) - 2):
        n = max(int(np.linalg.norm(q[i + 1] - q[i]) / step), 2)
        for k in range(n):
            s = k / n
            out.append(0.5 * ((2 * q[i]) + (q[i + 1] - q[i - 1]) * s
                              + (2 * q[i - 1] - 5 * q[i] + 4 * q[i + 1] - q[i + 2]) * s * s
                              + (3 * q[i] - q[i - 1] - 3 * q[i + 1] + q[i + 2]) * s ** 3))
    return np.array(out + [p[-1]])


def gem_dims():
    """寶石半長、半寬、切角（mm），以及相對於標準寬度 15 mm 的倍率。"""
    w = CFG["gem_width"]
    return CFG["gem_length"] / 2, w / 2, CFG["gem_corner"] * w, w / 15.0


def gem_steps(key):
    """階梯切面表：((水平寬度 mm, 角度), …)，依寶石大小等比縮放。"""
    return tuple((w * gem_dims()[3], ang) for w, ang in CFG[key])


def octagon(offset, corner_r=0.0, seg=6):
    """寶石外形往內縮 offset 後的八角輪廓（x, z），可帶圓角。"""
    a0, b0, c0, _ = gem_dims()
    a, b = a0 - offset, b0 - offset
    c = max(a + b - (a0 + b0 - c0) + math.sqrt(2) * offset, 0.02)
    pts = np.array([(b, -a + c), (b, a - c), (b - c, a), (-b + c, a), (-b, a - c), (-b, -a + c), (-b + c, -a), (b - c, -a)])
    if corner_r <= 0:
        return pts
    out = []
    for i, p in enumerate(pts):
        u, v = pts[i - 1] - p, pts[(i + 1) % 8] - p
        k = min(corner_r, np.linalg.norm(u) * 0.45, np.linalg.norm(v) * 0.45)
        s, e = p + u / np.linalg.norm(u) * k, p + v / np.linalg.norm(v) * k
        out += [(1 - t) ** 2 * s + 2 * t * (1 - t) * p + t * t * e for t in np.linspace(0, 1, seg)]
    return np.array(out)


def gem_profile(steps, offset):
    """階梯切面在水平內縮 offset 處的（高度, 角度）。"""
    h = CFG["gem_girdle"] / 2
    for w, ang in steps:
        if offset <= w:
            return h + offset * math.tan(math.radians(ang)), math.radians(ang)
        h, offset = h + w * math.tan(math.radians(ang)), offset - w
    return h, math.radians(ang)


def gem_offset_at(steps, height):
    """gem_profile 的反函數：某高度處內縮多少。"""
    h, x = CFG["gem_girdle"] / 2, 0.0
    for w, ang in steps:
        t = math.tan(math.radians(ang))
        if height <= h + w * t:
            return x + max(height - h, 0) / t, math.radians(ang)
        h, x = h + w * t, x + w
    return x, math.radians(ang)


# ═════════════════════════════ 3. 場景工具 ═════════════════════════════
class Graph:
    """節點樹小幫手：輸入可給數值或直接給另一個節點／接口。"""

    def __init__(self, tree):
        self.t = tree

    def add(self, kind, inputs=None, **props):
        n = self.t.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        for k, v in (inputs or {}).items():
            self.plug(n, k, v)
        return n

    def plug(self, node, key, v):
        if isinstance(key, str) and key not in node.inputs:
            return                                      # 舊版 Blender 沒有的接口直接略過
        if isinstance(v, bpy.types.Node):
            v = v.outputs[0]
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, node.inputs[key])
        else:
            node.inputs[key].default_value = v

    def math(self, op, a, b=0.0, c=0.0, clamp=False):
        n = self.t.nodes.new("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        for i, v in enumerate((a, b, c)):
            self.plug(n, i, v)
        return n.outputs[0]

    def total(self, terms):
        acc = terms[0]
        for x in terms[1:]:
            acc = self.math("ADD", acc, x)
        return acc

    def ramp(self, fac, stops, mode="EASE"):
        n = self.add("ShaderNodeValToRGB", {"Fac": fac})
        n.color_ramp.interpolation = mode
        el = n.color_ramp.elements
        while len(el) < len(stops):
            el.new(0.5)
        for e, (pos, col) in zip(el, stops):
            e.position, e.color = pos, (*col, 1.0)
        return n.outputs[0]

    def scale(self, vec, k):
        n = self.t.nodes.new("ShaderNodeVectorMath")
        n.operation = "SCALE"
        self.plug(n, 0, vec)
        self.plug(n, "Scale", k)
        return n.outputs[0]

    def arrange(self):
        """依連線深度排版，打開節點編輯器即可閱讀。"""
        depth = {}

        def walk(n, d):
            if depth.get(n.name, -1) >= d:
                return
            depth[n.name] = d
            for s in n.inputs:
                for ln in s.links:
                    walk(ln.from_node, d + 1)
        for n in self.t.nodes:
            if not any(o.is_linked for o in n.outputs):
                walk(n, 0)
        col = {}
        for n in self.t.nodes:
            d = depth.get(n.name, 0)
            n.location = (-240 * d, -col.get(d, 0))
            col[d] = col.get(d, 0) + 110 + 24 * len(n.inputs)


def enable_nodes(idblock):
    if not getattr(idblock, "node_tree", None):         # 5.x 預設已有節點樹，此屬性將於 6.0 移除
        idblock.use_nodes = True
    return idblock.node_tree


def set_input(modifier, ident, value):
    """設定幾何節點修改器的輸入值（5.x 與 4.5 LTS 的介面不同）。"""
    if hasattr(modifier, "properties"):
        getattr(modifier.properties.inputs, ident).value = value
    else:
        modifier[ident] = value


class Stage:
    """目前場景：集合、控制器與物件建立。"""

    def __init__(self, scene):
        self.scene, self.coll, self.mat, self.ctrl = scene, {}, {}, {}
        for name in COLLECTIONS:
            self.collection(name)

    def collection(self, name):
        if name not in self.coll:
            c = bpy.data.collections.new(name)
            self.scene.collection.children.link(c)
            self.coll[name] = c
        return self.coll[name]

    def place(self, ob, coll, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
        self.collection(coll).objects.link(ob)
        ob.location = Vector(loc) * MM
        ob.rotation_euler = [math.radians(a) for a in rot]
        if parent:
            ob.parent = self.ctrl[parent] if isinstance(parent, str) else parent
        return ob

    def control(self, name, loc, parent=None, size=12, shape="RING"):
        """控制器：平放的圓環線（好選取、不會被渲染）或十字空物件。"""
        if shape == "RING":
            cu = bpy.data.curves.new(name, "CURVE")
            sp = cu.splines.new("POLY")
            sp.points.add(63)
            sp.points.foreach_set("co", np.column_stack([circle(size, 0, 64) * MM, np.ones(64)]).ravel())
            sp.use_cyclic_u = True
            ob = bpy.data.objects.new(name, cu)
            ob.hide_render = True
        else:
            ob = bpy.data.objects.new(name, None)
            ob.empty_display_type, ob.empty_display_size = shape, size * MM
        self.ctrl[name] = self.place(ob, "10_控制器 Rig", parent, loc)
        return ob

    def mesh(self, name, geo, mat, coll, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), smooth=True, bevel=0.0):
        verts, faces = geo
        me = bpy.data.meshes.new(name)
        me.from_pydata((np.asarray(verts) * MM).tolist(), [], faces)
        me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
        me.materials.append(self.mat[mat])
        ob = self.place(bpy.data.objects.new(name, me), coll, parent, loc, rot)
        if bevel:
            b = ob.modifiers.new("倒角 Bevel", "BEVEL")
            b.width, b.segments, b.limit_method, b.angle_limit = bevel * MM, 4, "ANGLE", math.radians(40)
            b.harden_normals = True
        me.update()
        return ob


# ═════════════════════════════ 4. 物理材質 ═════════════════════════════
def absorption(transmit, depth_mm):
    """比爾–朗伯定律：由「走 depth 後剩多少」換算 Cycles 體積吸收的顏色與密度。"""
    sigma = [-math.log(min(max(t, 1e-4), 0.9999)) / (depth_mm * MM) for t in transmit]
    k = max(sigma)
    return (*[1 - s / k for s in sigma], 1.0), k


def make_materials(st):
    def new(name, viewport, metal=0.0, rough=0.3, alpha=1.0):
        m = bpy.data.materials.new(name)
        m.diffuse_color, m.metallic, m.roughness = (*viewport, alpha), metal, rough       # 編輯視窗的顯示色
        nt = enable_nodes(m)
        nt.nodes.clear()
        g = Graph(nt)
        return m, g, g.add("ShaderNodeOutputMaterial")

    def finish(key, m, g):
        g.arrange()
        st.mat[key] = m

    # 海藍寶：折射 + 體積吸收（越厚越藍）
    m, g, out = new("AE_Aquamarine 海藍寶", (0.25, 0.75, 0.95), 0.0, 0.05, 0.6)
    surf = g.add("ShaderNodeBsdfPrincipled", {
        "Base Color": (1, 1, 1, 1), "Roughness": 0.0, "IOR": CFG["gem_ior"], "Transmission Weight": 1.0,
        "Transmission Dispersion Scale": CFG["gem_fire"], "Transmission Dispersion Abbe Number": CFG["gem_abbe"]})
    col, dens = absorption(CFG["gem_transmit"], 10.0)
    g.plug(out, "Surface", surf)
    g.plug(out, "Volume", g.add("ShaderNodeVolumeAbsorption", {"Color": col, "Density": dens}))
    finish("gem", m, g)

    # 金屬：以量測的複數折射率 (n, k) 計算反射，拋光面帶極細拉絲
    def metal(key, name, n, k, rough, view, f82=None):
        m, g, out = new(name, view, 1.0, rough)
        tex = g.add("ShaderNodeTexNoise", {"Vector": g.add("ShaderNodeTexCoord").outputs["Object"],
                                           "Scale": 900.0, "Detail": 3.0})
        r = g.math("MULTIPLY_ADD", tex.outputs[0], rough * 0.8, rough * 0.6)
        nrm = {}
        if f82:                                                            # 橫向髮絲紋：LOGO 呈現拉絲金屬而非白漆
            line = g.add("ShaderNodeMapping", {"Vector": g.add("ShaderNodeTexCoord").outputs["Object"], "Scale": (90, 5200, 5200)})
            line = g.add("ShaderNodeTexNoise", {"Vector": line, "Scale": 1.0, "Detail": 2.0})
            nrm = {"Normal": g.add("ShaderNodeBump", {"Strength": 0.35, "Distance": 0.02 * MM, "Height": line.outputs[0]})}
        b = (g.add("ShaderNodeBsdfMetallic", {"Roughness": r, "Base Color": (*f82, 1.0), **nrm}, fresnel_type="F82") if f82 else
             g.add("ShaderNodeBsdfMetallic", {"Roughness": r, "IOR": n, "Extinction": k}, fresnel_type="PHYSICAL_CONDUCTOR"))
        g.plug(out, "Surface", b)
        finish(key, m, g)
    metal("platinum", "AE_Platinum 鉑金", (2.3757, 2.0847, 1.8453), (4.2655, 3.7153, 3.1365), 0.07, (0.80, 0.80, 0.80))
    metal("silver", "AE_Silver 鍍銠銀", None, None, 0.16, (0.86, 0.88, 0.92), (0.58, 0.61, 0.66))

    # 深藍絲絨：深色底 + 微纖維絨光（Sheen），絨毛倒向以噪波變化
    m, g, out = new("AE_Velvet 深藍絲絨", (0.01, 0.03, 0.14), 0.0, 1.0)
    pos = g.add("ShaderNodeTexCoord").outputs["Object"]
    nap = g.add("ShaderNodeTexNoise", {"Vector": pos, "Scale": 55.0, "Detail": 4.0, "Distortion": 0.6}).outputs[0]
    g.plug(out, "Surface", g.add("ShaderNodeBsdfPrincipled", {
        "Base Color": g.ramp(nap, [(0.30, (0.0018, 0.0058, 0.040)), (0.70, (0.0048, 0.0160, 0.105))]),
        "Roughness": 1.0, "Specular IOR Level": 0.05,
        "Sheen Weight": g.math("MULTIPLY_ADD", nap, 1.1, 0.35, clamp=True), "Sheen Roughness": 0.38,
        "Sheen Tint": (0.13, 0.28, 0.85, 1.0)}))
    finish("velvet", m, g)

    m, g, out = new("AE_VelvetPile 絲絨纖維", (0.01, 0.03, 0.14), 0.0, 0.5)
    g.plug(out, "Surface", g.add("ShaderNodeBsdfPrincipled", {
        "Base Color": (0.0085, 0.029, 0.195, 1.0), "Roughness": 0.45, "Specular IOR Level": 0.35}))
    finish("pile", m, g)

    # 盒內緞面襯布
    m, g, out = new("AE_Satin 緞面襯布", (0.02, 0.06, 0.22), 0.0, 0.4)
    pos = g.add("ShaderNodeTexCoord").outputs["Object"]
    fold = g.add("ShaderNodeTexNoise", {"Vector": pos, "Scale": 38.0, "Detail": 2.0}).outputs[0]
    g.plug(out, "Surface", g.add("ShaderNodeBsdfPrincipled", {
        "Base Color": (0.0022, 0.0080, 0.045, 1.0), "Roughness": 0.50, "Specular IOR Level": 0.35, "Specular Tint": (0.18, 0.36, 1.0, 1.0),
        "Sheen Weight": 0.15, "Sheen Tint": (0.15, 0.32, 1.0, 1.0),
        "Normal": g.add("ShaderNodeBump", {"Strength": 0.25, "Distance": 0.6 * MM, "Height": fold})}))
    finish("satin", m, g)

    # 深海大理石底座（帶細銀脈）
    m, g, out = new("AE_Marble 深海石", (0.01, 0.03, 0.09), 0.0, 0.08)
    pos = g.add("ShaderNodeTexCoord").outputs["Object"]
    vein = g.add("ShaderNodeTexNoise", {"Vector": pos, "Scale": 26.0, "Detail": 9.0, "Roughness": 0.62, "Distortion": 1.6})
    v = g.math("ABSOLUTE", g.math("SUBTRACT", vein.outputs[0], 0.5))
    g.plug(out, "Surface", g.add("ShaderNodeBsdfPrincipled", {
        "Base Color": g.ramp(v, [(0.0, (0.16, 0.22, 0.32)), (0.018, (0.010, 0.026, 0.070)), (0.20, (0.0012, 0.0045, 0.016))], "LINEAR"),
        "Roughness": 0.07, "IOR": 1.52}))
    finish("marble", m, g)

    # 水
    m, g, out = new("AE_Water 水", (0.02, 0.15, 0.30), 0.0, 0.05, 0.5)
    g.plug(out, "Surface", g.add("ShaderNodeBsdfGlass", {"Color": (1, 1, 1, 1), "Roughness": 0.0, "IOR": 1.333}))
    finish("water", m, g)

    # 自發光布景：背景幕、池底、光環（不參與光源取樣，乾淨無雜點）
    def emitter(key, name, view, build, sampling="NONE"):
        m, g, out = new(name, view)
        color, strength = build(g)
        g.plug(out, "Surface", g.add("ShaderNodeEmission", {"Color": color, "Strength": strength}))
        m.cycles.emission_sampling = sampling
        finish(key, m, g)

    def sky(g):
        xyz = g.add("ShaderNodeSeparateXYZ", {0: g.add("ShaderNodeNewGeometry").outputs["Position"]})
        x, y, z = xyz.outputs
        base = g.ramp(g.math("DIVIDE", z, 1.3), [(0.0, (0.0030, 0.021, 0.074)), (0.16, (0.0016, 0.0110, 0.044)),
                                               (0.55, (0.0006, 0.0036, 0.017)), (1.0, (0.0003, 0.0014, 0.007))])
        gx = g.math("POWER", g.math("DIVIDE", x, 0.42), 2.0)
        gz = g.math("POWER", g.math("DIVIDE", g.math("SUBTRACT", z, 0.03), 0.24), 2.0)
        spot = g.math("MULTIPLY", g.math("EXPONENT", g.math("MULTIPLY", g.math("ADD", gx, gz), -1.0)),
                      g.math("GREATER_THAN", y, 0.0))
        glow = g.scale((0.007, 0.082, 0.220), spot)
        # 攝影機後方的大型柔光天幕（畫面看不到）：照亮寶石內部階梯切面與鉑金
        side = g.math("ADD", g.math("MULTIPLY", x, -0.574 / 1.2), g.math("MULTIPLY", y, -0.819 / 1.2))
        fy = g.math("POWER", g.math("DIVIDE", g.math("ADD", side, 0.25), 1.25, clamp=True), 1.5)
        fz = g.math("MULTIPLY", g.math("SUBTRACT", z, 0.02), 2.6, clamp=True)
        # 分成數片直立燈板：金屬與切面才會出現明暗層次，不會白成一片
        bars = g.math("MULTIPLY_ADD", g.math("COSINE", g.math("MULTIPLY", g.math("ARCTAN2", x, y), 10.0)), 1.3, 0.75, clamp=True)
        bars = g.math("MULTIPLY_ADD", bars, 0.75, 0.25)
        tent = g.scale((0.80, 0.93, 1.0), g.math("MULTIPLY", g.math("MULTIPLY", g.math("MULTIPLY", fy, fz), bars), 2.6))
        add = [g.t.nodes.new("ShaderNodeVectorMath") for _ in range(2)]
        for n, a, b in ((add[0], base, glow), (add[1], add[0], tent)):
            g.plug(n, 0, a)
            g.plug(n, 1, b)
        return add[1].outputs[0], 1.0
    emitter("sky", "AE_Backdrop 深海背景", (0.01, 0.05, 0.16), sky)

    def pool(g):
        p = g.add("ShaderNodeNewGeometry").outputs["Position"]
        d = g.math("DIVIDE", g.add("ShaderNodeVectorMath", {0: p}, operation="LENGTH").outputs["Value"], 0.55)
        return g.ramp(d, [(0.0, (0.0040, 0.056, 0.140)), (0.30, (0.0014, 0.0170, 0.056)), (1.0, (0.0003, 0.0026, 0.012))]), 1.0
    emitter("pool", "AE_Pool 池底光", (0.01, 0.10, 0.22), pool)
    emitter("halo", "AE_Halo 海平線光環", (0.7, 0.95, 1.0), lambda g: ((0.55, 0.86, 1.0, 1.0), 14.0), "FRONT")


# ═════════════════════════════ 5. 商品建模 ═════════════════════════════
def gem_planes():
    """57 刀的切割平面（寶石座標：x 寬、y 深度、z 長；桌面朝 -y）。"""
    a, b, c, _ = gem_dims()
    crown, pavilion = gem_steps("gem_crown"), gem_steps("gem_pavilion")
    sides = [((1, 0), b), ((-1, 0), b), ((0, 1), a), ((0, -1), a)]
    sides += [((sx / math.sqrt(2), sz / math.sqrt(2)), (a + b - c) / math.sqrt(2)) for sx in (1, -1) for sz in (1, -1)]
    normals, dists = [], []

    def cut(n, d):
        normals.append(n)
        dists.append(d)
    top = gem_profile(crown, sum(w for w, _ in crown))[0]
    cut((0, -1, 0), top)                                                    # 桌面
    for (nx, nz), dist in sides:
        cut((nx, 0, nz), dist)                                              # 腰圍
        for steps, face in ((crown, -1), (pavilion, 1)):
            x, h = 0.0, CFG["gem_girdle"] / 2
            for w, ang in steps:                                            # 冠部／亭部階梯
                s, k = math.sin(math.radians(ang)), math.cos(math.radians(ang))
                cut((nx * s, face * k, nz * s), (dist - x) * s + h * k)
                x, h = x + w, h + w * math.tan(math.radians(ang))
    return normals, dists


def layout():
    """所有關鍵座標集中計算一次（世界座標 mm）。"""
    a, b, c, _ = gem_dims()
    gz = CFG["gem_gap"] + a
    eye_r, eye_w = 0.85, 0.26
    corner = np.array([b - c / 2, gz + a - c / 2])                         # 上方爪位中心
    rho = CFG["hook_r"] + CFG["link_width"] / 2 + 0.05

    def solve(hz):
        hook = np.array([CFG["hook_x"], hz])
        u = (hook - corner) / np.linalg.norm(hook - corner)
        eye = corner + u * (CFG["prong_r"] + eye_r)
        sag, alpha = 1.8, math.radians(-20)
        for _ in range(40):                                                # 找出鍊條與掛點圓的切點
            t1 = hook + rho * np.array([math.cos(alpha), math.sin(alpha)])
            j0 = eye + u * (eye_r - eye_w)
            chord = t1 - j0
            nrm = np.array([chord[1], -chord[0]]) / np.linalg.norm(chord)
            u = chord + 4 * sag * nrm
            u /= np.linalg.norm(u)
            head = chord - 4 * sag * nrm
            alpha = math.atan2(-head[0], head[1])
        t = np.linspace(0, 1, 1500)[:, None]
        strand = j0 + t * chord + 4 * sag * t * (1 - t) * nrm
        gam = math.radians(11)
        ang = np.linspace(alpha, math.pi / 2 + gam, 400)
        wrap = hook + rho * np.column_stack([np.cos(ang), np.sin(ang)])
        xs = np.linspace(wrap[-1, 0], 0, 800)
        k = math.tan(gam) / (2 * wrap[-1, 0])
        drape = np.column_stack([xs, wrap[-1, 1] + k * (xs ** 2 - wrap[-1, 0] ** 2)])
        path = np.vstack([strand, wrap[1:], drape[1:]])
        s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
        return dict(path=path, s=s, eye=eye, hook=hook, length=2 * (s[-1] + j0[0]))

    lo, hi = gz + a + 5, 500.0
    for _ in range(40):                                                    # 調整掛點高度使項鍊總長準確
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if solve(mid)["length"] < CFG["necklace_len"] else (lo, mid)
    return dict(solve(hi), gz=gz, eye_r=eye_r, eye_w=eye_w, corner=corner)


def chain_frames(lay):
    """右半邊每一節鍊節的中心、方向與滾轉角：相鄰鍊節互相垂直、彼此扣住不穿插。"""
    d, core = CFG["link_wire"], CFG["link_len"] - CFG["link_wire"]
    pitch = core - d - CFG["link_slack"]
    end = lay["s"][-1] - (2.0 - 0.42 - 0.02)                               # 末節扣住頂部彈簧扣
    n = math.ceil(end / pitch)
    n += 1 - n % 2                                                         # 奇數節，首尾都與相鄰圓環垂直
    s = np.linspace(0, end, n + 1)
    j = np.column_stack([np.interp(s, lay["s"], lay["path"][:, k]) for k in (0, 1)])
    out = []
    for i in range(n):
        t = j[i + 1] - j[i]
        t /= np.linalg.norm(t)
        twist = 38.0 * min(1.0, i / 14, (n - 1 - i) / 14)                  # 自然扭轉，讓每節都能受光
        out.append(((j[i] + j[i + 1]) / 2, t, math.radians(90 + 90 * i + twist)))
    return out, pitch


def build_jewel(st, lay):
    pend, gz = "CTRL_PENDANT", lay["gz"]
    a, b, c, k = gem_dims()
    off = (0, -1.8 * k, gz - lay["eye"][1])                                  # 腰圍中心相對吊點

    # ── 寶石 ──
    gem = st.mesh("AE_Gem_Aquamarine", convex_from_planes(*gem_planes()), "gem", "01_寶石 Gem", pend, off, smooth=False)
    edge = gem.modifiers.new("稜線微倒角", "BEVEL")
    edge.width, edge.segments, edge.limit_method = CFG["gem_edge"] * MM, 2, "NONE"

    # ── 四爪鑲座：兩圈托環 + 四支包角爪 + 兩個吊環 ──
    pav, crown, rr, pr = gem_steps("gem_pavilion"), gem_steps("gem_crown"), CFG["rail_r"], CFG["prong_r"]
    for name, depth in (("AE_Setting_RailTop", 1.9 * k), ("AE_Setting_RailBase", 5.6 * k)):
        x, ang = gem_offset_at(pav, depth)
        o = octagon(x - rr / math.sin(ang) - 0.02, corner_r=1.2)
        st.mesh(name, tube(np.column_stack([o[:, 0], np.full(len(o), depth), o[:, 1]]), rr, True, 20),
                "platinum", "02_鑲座 Setting", pend, off)
    prof, rad = [], []
    for y in np.array((6.7, 5.0, 3.4, 1.9, 0.9)) * k:                      # 亭部外側，貼著切面往上
        x, ang = gem_offset_at(pav, y)
        prof.append((-x + pr / math.sin(ang), y))
        rad.append(pr * 1.03)
    prof.append((pr - 0.28, 0.0))                                          # 腰圍卡槽
    rad.append(pr)
    for x, thin in ((0.45, 0.98), (1.30, 0.88), (2.15, 0.74)):             # 翻過腰圍壓住冠部，尖端漸細
        x *= k
        h, ang = gem_profile(crown, x)
        e = pr * thin - 0.22
        prof.append((-x + e * math.sin(ang), -h - e * math.cos(ang)))
        rad.append(pr * thin)
    cx, cz = b - c / 2, a - c / 2
    fine = smooth_path(np.column_stack([np.array(prof), rad]), 0.18)
    for i, (sx, sz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1)), 1):
        p = np.column_stack([sx * (cx + fine[:, 0] / math.sqrt(2)), fine[:, 1], sz * (cz + fine[:, 0] / math.sqrt(2))])
        st.mesh(f"AE_Setting_Prong_{i}", tube(p, fine[:, 2], seg=20, cap=7), "platinum", "02_鑲座 Setting", pend, off)
    phi = np.arange(48) * 2 * math.pi / 48
    ring = tube(np.column_stack([lay["eye_r"] * np.cos(phi), 0 * phi, lay["eye_r"] * np.sin(phi)]), lay["eye_w"], True, 14)
    for side, sx in (("R", 1), ("L", -1)):
        st.mesh(f"AE_Setting_Eyelet_{side}", ring, "platinum", "02_鑲座 Setting", pend, (sx * lay["eye"][0], 0, 0))

    # ── 項鍊：每一節都是獨立物件，共用同一份網格（改一節全部同步、極省記憶體） ──
    core, wid = CFG["link_len"] - CFG["link_wire"], CFG["link_width"] - CFG["link_wire"]
    half, r = (core - wid) / 2, wid / 2
    arc = np.linspace(-math.pi / 2, math.pi / 2, 19)
    right = np.column_stack([half + r * np.cos(arc), r * np.sin(arc)])
    oval = np.vstack([right, -right])
    link_geo = tube(np.column_stack([oval, np.zeros(len(oval))]), CFG["link_wire"] / 2, True, 14)
    frames, _ = chain_frames(lay)
    proto = st.mesh("AE_Link_R_001", link_geo, "platinum", "03_項鍊 Chain", "CTRL_PRODUCT")
    for side, sx in (("R", 1), ("L", -1)):
        for i, (c, t, roll) in enumerate(frames, 1):
            name = f"AE_Link_{side}_{i:03d}"
            ob = proto if name == proto.name else st.place(bpy.data.objects.new(name, proto.data), "03_項鍊 Chain", "CTRL_PRODUCT")
            x = Vector((sx * t[0], 0, t[1]))
            y = math.cos(roll) * Vector((-x.z, 0, x.x)) + sx * math.sin(roll) * Vector((0, 1, 0))
            m = Matrix((x, y, x.cross(y))).transposed().to_4x4()
            m.translation = Vector((sx * c[0], 0, c[1] - gz)) * MM
            ob.matrix_local = m
    top = lay["path"][-1][1] - gz
    st.mesh("AE_Clasp_Ring", tube(np.column_stack([2.0 * np.cos(phi), 0 * phi, 2.0 * np.sin(phi)]), 0.42, True, 16),
            "platinum", "03_項鍊 Chain", "CTRL_PRODUCT", (0, 0, top))
    st.mesh("AE_Clasp_Trigger", tube([(0, 0, 2.2), (0, 0, 3.3)], 0.32), "platinum", "03_項鍊 Chain", "CTRL_PRODUCT", (0, 0, top))

    # ── 頂部吊架（位於五個鏡位的畫面之外） ──
    hx, hz = CFG["hook_x"], lay["hook"][1] - gz
    parts = {"Bar": ([(-hx - 8, 8, hz), (hx + 8, 8, hz)], 1.6), "PinR": ([(hx, 8, hz), (hx, -3, hz)], CFG["hook_r"]),
             "PinL": ([(-hx, 8, hz), (-hx, -3, hz)], CFG["hook_r"]),
             "RodR": ([(30, 8, hz), (30, 8, 1000)], 1.0), "RodL": ([(-30, 8, hz), (-30, 8, 1000)], 1.0)}
    for n, (p, rad) in parts.items():
        st.mesh(f"AE_Hanger_{n}", tube(p, rad), "platinum", "04_吊架 Hanger", "CTRL_PRODUCT")


def velvet_pile(st, targets):
    """絲絨絨毛：在布面長出真實短纖維，倒向如手撫過般起伏。每塊布一個毛髮物件，隨布面一起移動。"""
    ng = bpy.data.node_groups.new("AE_絲絨絨毛", "GeometryNodeTree")
    ng.is_modifier = True
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    cloth = ng.interface.new_socket("布面", in_out="INPUT", socket_type="NodeSocketObject").identifier
    for name, v, hi in (("每平方毫米根數", CFG["pile_density"], 200.0), ("絨毛長度", CFG["pile_len"] * MM, 0.005)):
        k = ng.interface.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat")
        k.default_value, k.min_value, k.max_value = v, 0.0, hi
    g = Graph(ng)
    gi = g.add("NodeGroupInput")
    src = g.add("GeometryNodeObjectInfo", {"Object": gi.outputs[0]}, transform_space="RELATIVE")
    pts = g.add("GeometryNodeDistributePointsOnFaces", {"Mesh": src.outputs["Geometry"], "Density": g.math("MULTIPLY", gi.outputs[1], 1e6),
                                                             "Selection": g.add("GeometryNodeInputNamedAttribute", {"Name": "pile"}, data_type="BOOLEAN")})
    nap = g.add("ShaderNodeTexNoise", {"Scale": 48.0, "Detail": 2.0, "Distortion": 0.5}, noise_dimensions="3D")
    lean = g.add("ShaderNodeVectorMath", {0: nap.outputs["Color"], 1: (0.5, 0.5, 0.5)}, operation="SUBTRACT")
    rnd = g.add("FunctionNodeRandomValue", data_type="FLOAT_VECTOR")
    rnd.inputs[0].default_value, rnd.inputs[1].default_value = (-0.38, -0.38, -0.38), (0.38, 0.38, 0.38)
    way = g.add("ShaderNodeVectorMath", {0: pts.outputs["Normal"], 1: g.scale(lean, 3.4)}, operation="ADD")
    way = g.add("ShaderNodeVectorMath", {0: way, 1: rnd.outputs[0]}, operation="ADD")
    rot = g.add("FunctionNodeAlignRotationToVector", {"Vector": way}, axis="Z")
    line = g.add("GeometryNodeCurvePrimitiveLine", {"Start": (0, 0, -0.1), "End": (0, 0, 1)})
    hair = g.add("GeometryNodeInstanceOnPoints", {"Points": pts.outputs["Points"], "Instance": line, "Rotation": rot, "Scale": gi.outputs[2]})
    hair = g.add("GeometryNodeRealizeInstances", {0: hair})
    hair = g.add("GeometryNodeSetCurveRadius", {"Curve": hair, "Radius": 0.012 * MM})
    hair = g.add("GeometryNodeSetMaterial", {"Geometry": hair, "Material": st.mat["pile"]})
    g.plug(g.add("NodeGroupOutput"), 0, hair)
    g.arrange()
    for ob, hidden in targets.items():
        ob = bpy.data.objects[ob]
        name = ob.name.replace("AE_", "AE_Pile_")
        flag = np.ones(len(ob.data.polygons), dtype=bool)
        flag[list(hidden)] = False                                         # 盒底等看不見的面不長毛，節省顯存
        ob.data.attributes.new("pile", "BOOLEAN", "FACE").data.foreach_set("value", flag)
        fur = st.place(bpy.data.objects.new(name, bpy.data.hair_curves.new(name)), "05_珠寶盒 Box", ob)
        fur.data.materials.append(st.mat["pile"])
        fur.hide_select = True
        m = fur.modifiers.new("絲絨絨毛", "NODES")
        m.node_group = ng
        set_input(m, cloth, ob)
        m.show_viewport = False                                            # 只在渲染時生成，編輯視窗保持流暢


RIM = 0.72                                                                 # 盒緣銀框高出絲絨的厚度


def hinge():
    """鉸鏈軸心：盒蓋繞此軸開合，闔上時上下兩道銀框剛好貼合。"""
    return (0, CFG["box_size"] / 2 + 0.9, CFG["box_h"] + RIM + 0.02)


def build_box(st):
    w, h, lh, base = CFG["box_size"], CFG["box_h"], CFG["lid_h"], CFG["plinth_h"]
    coll, wall = "05_珠寶盒 Box", 3.2
    st.mesh("AE_Plinth", loft([circle(56, -20), circle(56, base)]), "marble", coll, None, (*CFG["box_pos"], 0), bevel=0.7)

    def shell(depth, floor):
        k = wall * 2
        return loft([rounded_rect(w, w, 6, 0), rounded_rect(w, w, 6, depth), rounded_rect(w - k, w - k, 6 - wall + 0.8, depth),
                     rounded_rect(w - k, w - k, 6 - wall + 0.8, floor)])

    def pillow(size, z, rise, r, power=2):
        """邊緣圓潤、中央微鼓的軟墊（power 越大中央越平）。"""
        loops = [rounded_rect(size, size, r, z - 4)]
        for k in np.linspace(0, 1, 9):
            a = k * math.pi / 2
            loops.append(rounded_rect(size - 6 * (1 - math.cos(a)), size - 6 * (1 - math.cos(a)), r, z - 3 + 3 * math.sin(a)))
        for k in np.linspace(0.12, 0.97, 9):
            s = (size - 6) * (1 - k)
            loops.append(rounded_rect(s, s, max(r * (1 - k), 0.3), z + rise * (1 - (1 - k) ** power)))
        return loft(loops)

    st.mesh("AE_Box_Base", shell(h, 3.0), "velvet", coll, "CTRL_BOX", bevel=1.1)
    trim = lambda z: tube(rounded_rect(w - 1.5, w - 1.5, 5.6, z), 0.62, True, 12)
    st.mesh("AE_Box_Trim", trim(h + 0.1), "silver", coll, "CTRL_BOX")
    # 內墊：前後兩塊絲絨墊夾出一道收鍊的凹槽
    inner = w - wall * 2 - 0.6
    for name, sy in (("Front", -1), ("Back", 1)):
        v, f = pillow(inner, h - 4.5, 1.6, 4.0)
        v = v * np.array([1, 0.5, 1]) + np.array([0, sy * inner * 0.2515, 0])
        st.mesh(f"AE_Box_Cushion_{name}", (v, f), "velvet", coll, "CTRL_BOX")
    st.mesh("AE_Box_Button", loft([rounded_rect(9, 3.2, 1.5, z) for z in (0, 1.1)]), "silver", coll, "CTRL_BOX",
            (0, -w / 2 + 0.2, h - 5.5), (90, 0, 0), bevel=0.3)
    st.mesh("AE_Box_Hinge", tube([(-17, 0, 0), (17, 0, 0)], 1.3), "silver", coll, "CTRL_BOX", hinge())

    # 盒蓋：原點在鉸鏈軸，旋轉 CTRL_LID 的 X 即可開合
    lid, yc = "CTRL_LID", -hinge()[1]
    v, f = shell(lh, 3.0)
    v = v * np.array([1, 1, -1]) + np.array([0, yc, lh + RIM])             # 翻面：開口朝下
    st.mesh("AE_Lid_Shell", (v, [tuple(reversed(q)) for q in f]), "velvet", coll, lid, bevel=1.1)
    v, f = trim(RIM - 0.1)
    st.mesh("AE_Lid_Trim", (v + np.array([0, yc, 0]), f), "silver", coll, lid)
    v, f = pillow(w - wall * 2 - 0.6, 0, 0.5, 4.0, 8)
    v = v * np.array([1, 1, -1]) + np.array([0, yc, 5.0 + RIM])
    st.mesh("AE_Lid_Lining", (v, [tuple(reversed(q)) for q in f]), "satin", coll, lid)

    velvet_pile(st, {"AE_Box_Base": (-1, -2), "AE_Lid_Shell": (-1,), "AE_Box_Cushion_Front": (-2,), "AE_Box_Cushion_Back": (-2,)})

    # 銀色立體 LOGO（文字為可編輯文字物件；徽章讀取 assets/logo/emblem.svg，可換成自己的向量圖）
    st.control("CTRL_LOGO", (0, yc, 4.5 + RIM), lid, 8, "PLAIN_AXES").rotation_euler = (math.pi, 0, 0)
    add_emblem(st, ASSETS / "logo" / "emblem.svg", 25.0, (0, 9.5, 0))
    add_text(st, "AE_Logo_EN", CFG["brand_en"], CFG["font_en"], 50.0, (0, -11.0, 0), 1.10)
    add_text(st, "AE_Logo_ZH", CFG["brand_zh"], CFG["font_zh"], 25.0, (0, -20.0, 0), 1.45)


def add_text(st, name, body, font_file, width, loc, tracking):
    cu = bpy.data.curves.new(name, "FONT")
    path = ASSETS / "fonts" / font_file
    if path.is_file():
        cu.font = bpy.data.fonts.load(str(path), check_existing=True)
        if not cu.font.packed_file:
            cu.font.pack()                                                 # 字型包進 .blend，搬移檔案也不會遺失
    cu.body, cu.align_x, cu.align_y, cu.space_character, cu.size = body, "CENTER", "CENTER", tracking, 0.01
    ob = st.place(bpy.data.objects.new(name, cu), "05_珠寶盒 Box", "CTRL_LOGO", loc)
    bpy.context.view_layer.update()
    cu.size *= width * MM / max(ob.dimensions.x, 1e-6)
    cu.extrude, cu.bevel_depth, cu.bevel_resolution, cu.resolution_u = 0.30 * MM, 0.09 * MM, 3, 16
    cu.materials.append(st.mat["silver"])
    return ob


def add_emblem(st, svg, height, loc):
    import addon_utils
    addon_utils.enable("io_curve_svg")
    before, cols = set(bpy.data.objects), set(bpy.data.collections)
    bpy.ops.import_curve.svg(filepath=str(svg))
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    pts = np.array([o.matrix_world @ Vector(c) for o in new for c in o.bound_box])
    lo, hi = pts.min(0), pts.max(0)
    k = height * MM / (hi[1] - lo[1])
    for i, o in enumerate(new, 1):
        for c in list(o.users_collection):
            c.objects.unlink(o)
        o.name = o.data.name = f"AE_Logo_Emblem_{i}"
        o.data.transform(Matrix.Scale(k, 4) @ Matrix.Translation(-Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0))) @ o.matrix_world)
        o.matrix_world = Matrix()
        o.data.dimensions, o.data.fill_mode = "2D", "BOTH"
        o.data.extrude, o.data.bevel_depth, o.data.bevel_resolution = 0.30 * MM, 0.09 * MM, 3
        o.data.materials.clear()
        o.data.materials.append(st.mat["silver"])
        st.place(o, "05_珠寶盒 Box", "CTRL_LOGO", loc)
    for c in [c for c in bpy.data.collections if c not in cols]:
        bpy.data.collections.remove(c)


# ═════════════════════════════ 6. 水面與攝影棚 ═════════════════════════════
def build_water(st):
    """水面由幾何節點即時生成：修改器面板可調漣漪高度、波長、範圍與精細度。"""
    ng = bpy.data.node_groups.new("AE_水面漣漪", "GeometryNodeTree")
    ng.is_modifier = True
    g = Graph(ng)
    sock = {}

    def param(name, value, lo, hi, kind="NodeSocketFloat", subtype=None):
        s = ng.interface.new_socket(name, in_out="INPUT", socket_type=kind)
        if subtype:
            s.subtype = subtype
        s.default_value, s.min_value, s.max_value = value, lo, hi
        sock[name] = len(sock)
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    param("漣漪高度", CFG["ripple_h"] * MM, 0, 0.005, subtype="DISTANCE")
    param("漣漪波長", CFG["ripple_len"] * MM, 0.002, 0.2, subtype="DISTANCE")
    param("漣漪範圍", CFG["ripple_fade"] * MM, 0.005, 1.0, subtype="DISTANCE")
    param("微波高度", CFG["swell_h"] * MM, 0, 0.005, subtype="DISTANCE")
    param("徑向精細度", 480, 60, 2000, "NodeSocketInt")
    param("環向精細度", 512, 60, 2000, "NodeSocketInt")
    gi = g.add("NodeGroupInput")
    val = lambda name: gi.outputs[sock[name]]

    # 極座標網格：中心密、外圍疏，頂點集中在看得見漣漪的地方
    grid = g.add("GeometryNodeMeshGrid", {"Size X": 1.0, "Size Y": 1.0, "Vertices X": val("徑向精細度"), "Vertices Y": val("環向精細度")})
    xyz = g.add("ShaderNodeSeparateXYZ", {0: g.add("GeometryNodeInputPosition")})
    u = g.math("ADD", xyz.outputs[0], 0.5)
    phi = g.math("MULTIPLY", g.math("ADD", xyz.outputs[1], 0.5), 2 * math.pi)
    r = g.math("ADD", g.math("MULTIPLY", u, 0.29), g.math("MULTIPLY", g.math("POWER", u, 6.0), 0.98))
    x, y = g.math("MULTIPLY", r, g.math("COSINE", phi)), g.math("MULTIPLY", r, g.math("SINE", phi))

    # 時間 0→1 為一個循環；所有波的週期都是整數，360° 影片首尾無縫
    f = g.math("MAXIMUM", g.math("SUBTRACT", g.add("GeometryNodeInputSceneTime").outputs["Frame"], CFG["spin_start"]), 0.0)
    tau = g.math("DIVIDE", f, float(CFG["spin_frames"]))

    def rings(cx, cy, amp, lam, cycles):
        d = g.math("SQRT", g.math("ADD", g.math("POWER", g.math("SUBTRACT", x, cx), 2.0), g.math("POWER", g.math("SUBTRACT", y, cy), 2.0)))
        env = g.math("DIVIDE", amp, g.math("ADD", 1.0, g.math("DIVIDE", d, val("漣漪範圍"))))
        ph = g.math("SUBTRACT", g.math("DIVIDE", d, lam), g.math("MULTIPLY", tau, float(cycles)))
        return g.math("MULTIPLY", env, g.math("COSINE", g.math("MULTIPLY", ph, 2 * math.pi)))
    waves = [rings(0.0, 0.0, val("漣漪高度"), val("漣漪波長"), 6),
             rings(CFG["box_pos"][0] * MM, CFG["box_pos"][1] * MM, g.math("MULTIPLY", val("漣漪高度"), 0.30),
                   g.math("MULTIPLY", val("漣漪波長"), 0.85), 5)]
    for lam, deg, amp, ph, cyc in ((151, 12, 1.0, 0.3, 1), (97, 74, 0.55, 1.7, -2), (63, 131, 0.33, 4.0, 2), (41, 38, 0.16, 2.2, -3), (29, 101, 0.09, 5.1, 3)):
        kx, ky = math.cos(math.radians(deg)) / (lam * MM), math.sin(math.radians(deg)) / (lam * MM)
        phase = g.math("ADD", g.math("ADD", g.math("MULTIPLY", x, kx), g.math("MULTIPLY", y, ky)), g.math("MULTIPLY", tau, float(cyc)))
        waves.append(g.math("MULTIPLY", g.math("MULTIPLY", val("微波高度"), amp), g.math("SINE", g.math("MULTIPLY_ADD", phase, 2 * math.pi, ph))))
    pos = g.add("ShaderNodeCombineXYZ", {0: x, 1: y, 2: g.total(waves)})
    geo = g.add("GeometryNodeSetPosition", {"Geometry": grid, "Position": pos})
    geo = g.add("GeometryNodeMergeByDistance", {"Geometry": geo, "Distance": 1e-6})
    geo = g.add("GeometryNodeSetShadeSmooth", {0: geo})
    geo = g.add("GeometryNodeSetMaterial", {"Geometry": geo, "Material": st.mat["water"]})
    g.plug(g.add("NodeGroupOutput"), 0, geo)
    g.arrange()

    ob = st.mesh("AE_Water", (np.zeros((0, 3)), []), "water", "06_水面 Water")
    ob.modifiers.new("水面漣漪", "NODES").node_group = ng


def build_studio(st):
    coll = "07_攝影棚 Studio"
    prof = ((1200, -40), (1200, 520), (1165, 720), (1050, 930), (820, 1110), (480, 1230), (120, 1270))
    v, f = loft([circle(r, z, 96) for r, z in prof])
    dome = st.mesh("AE_Backdrop_Dome", (v, [tuple(reversed(q)) for q in f]), "sky", coll)    # 法線朝內：編輯時從外面看不擋視線
    floor = st.mesh("AE_Pool_Floor", loft([circle(1190, -CFG["water_depth"] - 4, 96), circle(1190, -CFG["water_depth"], 96)]), "pool", coll)
    for ob in (dome, floor):
        ob.hide_select, ob.visible_shadow = True, False
    # 由水面升起的光環：與倒影合成完整的圓，象徵「永恆」（兩端只沒入水下 1 mm，水中不會看到多餘的彎折）
    r, up = 58.0, 4.0
    dip = math.asin((up + 1.0) / r)
    a = np.linspace(-dip, math.pi + dip, 120)
    st.mesh("AE_Halo", tube(np.column_stack([r * np.cos(a), 0 * a, r * np.sin(a)]), 0.6, seg=10), "halo", coll, None, (0, 110, up))


def build_lights(st):
    """柔光箱（中心亮、邊緣漸暗，如實體柔光布）＋ 左右輪廓光。"""
    def softbox(name, loc, size, watt, color, aim=(0, 0, 40), core=0.35):
        L = bpy.data.lights.new(name, "AREA")
        L.shape, L.size, L.size_y, L.energy, L.color = "RECTANGLE", size[0] * MM, size[1] * MM, watt, color
        g = Graph(enable_nodes(L))
        em = next(n for n in g.t.nodes if n.type == "EMISSION")
        uv = g.add("ShaderNodeSeparateXYZ", {0: g.add("ShaderNodeNewGeometry").outputs["Parametric"]})
        edge = [g.math("MULTIPLY", g.math("SUBTRACT", 0.5, g.math("ABSOLUTE", g.math("SUBTRACT", s, 0.5))), 2.0) for s in uv.outputs[:2]]
        fall = [g.math("POWER", g.math("DIVIDE", e, 1.0 - core, clamp=True), 1.6) for e in edge]
        g.plug(em, "Strength", g.math("MULTIPLY", g.math("MULTIPLY", fall[0], fall[1]), 1.8))
        g.arrange()
        ob = st.place(bpy.data.objects.new(name, L), "08_燈光 Lights", "CTRL_LIGHTS", loc)
        ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        ob.visible_camera = False
        return ob
    softbox("AE_Key_Softbox 主柔光箱", (-420, -820, 560), (520, 620), 8.0, (0.98, 0.99, 1.0))
    softbox("AE_Strip_Front 前側條燈", (520, -780, 330), (240, 700), 3.6, (0.90, 0.96, 1.0))
    softbox("AE_Side_Softbox 側柔光箱", (-880, -120, 380), (480, 600), 4.0, (0.94, 0.98, 1.0))
    softbox("AE_Top_Softbox 頂光", (40, 120, 960), (620, 460), 4.0, (0.92, 0.97, 1.0))
    # 輪廓光只照商品與珠寶盒，不在水面留下燈箱倒影
    only = bpy.data.collections.new("LINK_輪廓光對象")
    for c in ("01_寶石 Gem", "02_鑲座 Setting", "03_項鍊 Chain", "05_珠寶盒 Box"):
        only.children.link(st.coll[c])
    for ob in (softbox("AE_Rim_L 左輪廓光", (-560, 480, 260), (110, 760), 3.5, (0.78, 0.92, 1.0)),
               softbox("AE_Rim_R 右輪廓光", (620, 430, 260), (110, 760), 3.5, (0.74, 0.90, 1.0), aim=(50, 0, 50))):
        ob.light_linking.receiver_collection = only


def build_cameras(st):
    sc = st.scene
    st.control("FOCUS_GEM", (0, -3.0 * gem_dims()[3], st.gz - st.eye_z), "CTRL_PENDANT", 2, "PLAIN_AXES")   # 對焦在桌面與腰圍之間，隨吊墜移動
    for i, (name, label, loc, target, lens, fstop, focus) in CAMERAS.items():
        if i in (2, 4, 6):                                                 # 近拍鏡位隨寶石大小等比遠近（座標以 20 mm 長為準）
            k = CFG["gem_length"] / 20.0
            fstop /= k                                                     # 景深比例也維持不變
            loc, target = [(x * k, y * k, st.gz + (z - 18.0) * k) for x, y, z in (loc, target)]
        cam = bpy.data.cameras.new(name)
        cam.lens, cam.sensor_width, cam.clip_start, cam.clip_end = lens, 36.0, 0.002, 10.0
        cam.display_size, cam.passepartout_alpha = 0.03, 0.85
        ob = st.place(bpy.data.objects.new(name, cam), "09_攝影機 Cameras", "CTRL_CAMERA_ORBIT", loc)
        tgt = st.control(f"AIM_{name[4:]}", target, "CTRL_CAMERA_ORBIT", 2, "PLAIN_AXES")
        c = ob.constraints.new("TRACK_TO")
        c.target, c.track_axis, c.up_axis = tgt, "TRACK_NEGATIVE_Z", "UP_Y"
        cam.dof.use_dof, cam.dof.focus_object, cam.dof.aperture_fstop, cam.dof.aperture_blades = True, st.ctrl[focus], fstop, 9
        mk = sc.timeline_markers.new(label, frame=i if i < 6 else CFG["spin_start"])
        mk.camera = ob                                                     # 拖曳時間軸 1–5 格即切換鏡位
    sc.camera = bpy.data.objects[CAMERAS[1][0]]


# ═════════════════════════════ 7. 動畫、後製與渲染設定 ═════════════════════════════
def fcurves_of(action):
    if hasattr(action, "fcurves"):                                         # 4.5 LTS
        return list(action.fcurves)
    return [fc for la in action.layers for s in la.strips for bag in s.channelbags for fc in bag.fcurves]


def build_spin(st):
    ob, f0 = st.ctrl["CTRL_PRODUCT"], CFG["spin_start"]
    for frame, ang in ((f0, 0.0), (f0 + CFG["spin_frames"], 2 * math.pi)):
        ob.rotation_euler.z = ang
        ob.keyframe_insert("rotation_euler", index=2, frame=frame)
    for fc in fcurves_of(ob.animation_data.action):
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
    ob.rotation_euler.z = 0.0


def build_compositor(scene):
    """極輕微的鏡頭光暈，讓寶石閃點與光環更有空氣感。"""
    if hasattr(scene, "compositor_effects") or hasattr(scene, "compositing_node_group"):
        ng = bpy.data.node_groups.new("AE_後製 Glare", "CompositorNodeTree")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        if hasattr(scene, "compositor_effects"):                           # 5.3 起
            scene.compositor_effects.new("鏡頭光暈").node_group = ng
        else:
            scene.compositing_node_group = ng
        g, out = Graph(ng), "NodeGroupOutput"
    else:                                                                  # 4.5 LTS
        scene.use_nodes = True
        g, out = Graph(scene.node_tree), "CompositorNodeComposite"
        g.t.nodes.clear()
    rl = g.add("CompositorNodeRLayers", scene=scene)
    gl = g.add("CompositorNodeGlare", {"Image": rl.outputs["Image"]})
    if hasattr(gl, "glare_type"):
        gl.glare_type, gl.quality = "BLOOM", "HIGH"
    else:
        gl.inputs["Type"].default_value, gl.inputs["Quality"].default_value = "Bloom", "High"
    for k, v in {"Threshold": 1.2, "Strength": 0.18, "Size": 0.45, "Maximum": 12.0, "Clamp": True}.items():
        g.plug(gl, k, v)
    g.plug(g.add(out), 0, gl)
    g.arrange()


def setup_render(scene):
    r, c, v = scene.render, scene.cycles, scene.view_settings
    r.engine, r.fps, r.film_transparent, r.use_persistent_data = "CYCLES", CFG["fps"], False, True
    r.resolution_percentage, r.use_sequencer = 100, False
    r.compositor_device = "CPU"                                            # 光暈很輕，用 CPU 合成最穩定（背景渲染免 GPU 繪圖介面）
    c.use_adaptive_sampling, c.use_light_tree = True, True
    c.max_bounces, c.transmission_bounces, c.glossy_bounces, c.diffuse_bounces = 32, 32, 12, 4   # 階梯切面需要多次內部反射
    c.volume_bounces, c.transparent_max_bounces = 0, 8
    c.caustics_reflective = c.caustics_refractive = True
    c.blur_glossy, c.sample_clamp_indirect = 0.2, 12.0
    c.use_denoising, c.denoiser = True, "OPENIMAGEDENOISE"
    c.denoising_input_passes, c.denoising_prefilter, c.denoising_use_gpu = "RGB_ALBEDO_NORMAL", "ACCURATE", True
    c.preview_samples, c.use_preview_denoising = 96, True
    v.view_transform = "AgX"
    v.look, v.exposure = "AgX - Medium High Contrast", 0.0
    scene.world = scene.world or bpy.data.worlds.new("AE_World")
    enable_nodes(scene.world)
    bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value, bg.inputs["Strength"].default_value = (0.0004, 0.002, 0.010, 1.0), 1.0
    u = scene.unit_settings
    u.system, u.length_unit, u.scale_length = "METRIC", "MILLIMETERS", 1.0
    scene.frame_start, scene.frame_end, scene.frame_current = 1, 5, 1
    r.filepath = "//output/render_"
    apply_quality(scene, "final")


def apply_quality(scene, name, res=None, samples=None):
    (w, h), smp, noise = QUALITY[name]
    w, h = res or (w, h)
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.cycles.samples, scene.cycles.adaptive_threshold = samples or smp, noise
    im = scene.render.image_settings
    if name == "spin":
        im.file_format, im.color_mode, im.quality = "JPEG", "RGB", 94
    else:
        im.file_format, im.color_mode, im.color_depth = "PNG", "RGB", "16" if name == "final" else "8"


def setup_device(scene, device="auto"):
    """自動選擇顯示卡：RTX → OptiX、Mac → Metal（含硬體光追）；找不到才用 CPU。"""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "METAL", "CUDA", "HIP", "ONEAPI") if device == "auto" else ():
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue                                                       # 此平台沒有這種介面
        prefs.refresh_devices()
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            if kind == "METAL":
                prefs.metalrt = "AUTO"
            scene.cycles.device = "GPU"
            log(f"渲染裝置：{kind} ── {'、'.join(d.name for d in gpus)}")
            return True
    prefs.compute_device_type = "NONE"
    scene.cycles.device = "CPU"
    log("渲染裝置：CPU" + ("（未偵測到可用顯示卡，請更新驅動程式）" if device == "auto" else ""))
    return False


def setup_viewport():
    """存檔時就把 3D 視窗設成攝影機視角與毫米級裁切，開檔即可用。"""
    for sc in bpy.data.screens:
        for sp in (a.spaces.active for a in sc.areas if a.type == "VIEW_3D"):
            sp.clip_start, sp.clip_end, sp.lens = 0.001, 20.0, 70
            sp.shading.type, sp.shading.color_type, sp.shading.show_backface_culling = "SOLID", "MATERIAL", True
            ov = sp.overlay
            ov.grid_scale, ov.show_relationship_lines = 0.01, False       # 不畫父子連線，畫面才乾淨
            ov.show_floor = ov.show_axis_x = ov.show_axis_y = False
            if sp.region_3d:
                sp.region_3d.view_perspective = "CAMERA"


# ═════════════════════════════ 8. 建立 / 渲染 / 介面 ═════════════════════════════
def build_scene(new_file=True):
    t0 = time.time()
    if new_file:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.name = PROJECT
    else:
        scene = bpy.data.scenes.new(PROJECT)
        bpy.context.window.scene = scene
        scene.name = PROJECT
    st, lay = Stage(scene), layout()
    setup_render(scene)
    make_materials(st)
    gz = st.gz = lay["gz"]
    st.eye_z = lay["eye"][1]
    st.control("CTRL_PRODUCT", (0, 0, gz), size=30)                        # 轉 Z：商品 360° 旋轉
    st.control("CTRL_PENDANT", (0, 0, st.eye_z - gz), "CTRL_PRODUCT", 9)     # 吊墜擺動
    st.control("CTRL_BOX", (*CFG["box_pos"], CFG["plinth_h"]), size=45).rotation_euler.z = math.radians(CFG["box_yaw"])
    st.control("CTRL_LID", hinge(), "CTRL_BOX", 20, "ARROWS")
    st.ctrl["CTRL_LID"].rotation_euler.x = -math.radians(CFG["lid_open"])  # 盒蓋開合
    st.control("CTRL_CAMERA_ORBIT", (0, 0, 0), size=120)                   # 轉 Z：任一鏡位繞行 360°
    st.control("CTRL_LIGHTS", (0, 0, 0), size=150)                         # 轉 Z：燈光掃過商品
    build_jewel(st, lay)
    build_box(st)
    build_water(st)
    build_studio(st)
    build_lights(st)
    build_cameras(st)
    build_spin(st)
    build_compositor(scene)
    setup_viewport()
    log(f"場景完成：{len(scene.objects)} 個物件，項鍊 {lay['length']:.0f} mm，用時 {time.time() - t0:.1f} 秒")
    return scene


def save_blend():
    BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND), compress=True)
    log(f"已儲存：{BLEND}")


def ensure_scene(rebuild=False):
    """沿用既有 .blend（保留你在 Blender 內的修改）；沒有才建立。"""
    if BLEND.is_file() and not rebuild:
        bpy.ops.wm.open_mainfile(filepath=str(BLEND))
        log(f"沿用現有場景：{BLEND.name}")
        if (ROOT / "aqua_eternal.py").stat().st_mtime > BLEND.stat().st_mtime:
            log("提示：aqua_eternal.py 在建立場景後有修改，要套用新參數請選「重建場景」（--rebuild）")
    else:
        if BLEND.is_file():
            bak = BLEND.with_name(f"{PROJECT}_backup_{time.strftime('%Y%m%d_%H%M%S')}.blend")
            shutil.copy2(BLEND, bak)
            log(f"原檔已備份：{bak.name}")
        build_scene()
        save_blend()
    return bpy.context.scene


def render_stills(scene, args):
    apply_quality(scene, args.quality, args.res, args.samples)
    w, h = scene.render.resolution_x, scene.render.resolution_y
    folder = OUTPUT / args.quality
    todo = [int(c) for c in args.cams.split(",")] if args.cams else [1, 2, 3, 4, 5]
    for k, i in enumerate(todo, 1):
        name, label = CAMERAS[i][:2]
        out = folder / f"{name[4:]}_{label}_{w}x{h}.png"
        if not args.force and out.is_file() and out.stat().st_mtime > BLEND.stat().st_mtime:
            log(f"({k}/{len(todo)}) {label} 已是最新，略過")
            continue
        t0, STATUS[0] = time.time(), f"({k}/{len(todo)}) {label}　"
        scene.frame_set(i if i < 6 else CFG["spin_start"])                 # 鏡位由時間軸標記綁定，換格即換鏡
        scene.camera, scene.render.filepath = bpy.data.objects[name], str(out)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        log(f"({k}/{len(todo)}) {label} 完成，{time.time() - t0:.0f} 秒 → {out.name}")


def render_spin(scene, args):
    apply_quality(scene, "spin", args.res, args.samples)
    folder, sub = OUTPUT / "360", f"frames_{scene.render.resolution_x}x{scene.render.resolution_y}"
    f0, n = CFG["spin_start"], CFG["spin_frames"]
    todo, done = range(f0, f0 + n, args.step), 0
    for f in todo:                                                         # 場景改過的舊影格作廢，其餘接續
        p = folder / sub / f"f_{f:04d}.jpg"
        if p.is_file():
            if args.force or p.stat().st_mtime < BLEND.stat().st_mtime:
                p.unlink()
            else:
                done += 1
    log(f"360° 共 {len(todo)} 張" + (f"，已完成 {done} 張，接續渲染" if done else ""))
    scene.frame_start, scene.frame_end, scene.frame_step = f0, f0 + n - 1, args.step
    scene.render.filepath, scene.render.use_overwrite = str(folder / sub / "f_####"), False
    write_viewer(folder, [f"{sub}/f_{f:04d}.jpg" for f in todo])
    t0, start = time.time(), done

    def saved(*_):
        nonlocal done
        done += 1
        left = (time.time() - t0) / (done - start) * (len(todo) - done) / 60
        log(f"360° {done}/{len(todo)} 張" + (f"，全部剩餘約 {left:.0f} 分鐘" if left >= 1 else ""))
    bpy.app.handlers.render_write.append(saved)
    bpy.ops.render.render(animation=True, scene=scene.name)
    log(f"360° 完成 → 用瀏覽器開啟 {folder / 'view360.html'}")


def write_viewer(folder, files):
    folder.mkdir(parents=True, exist_ok=True)
    html = (ASSETS / "view360_template.html").read_text(encoding="utf-8")
    (folder / "view360.html").write_text(html.replace("/*FRAMES*/", ",".join(f'"{f}"' for f in files)), encoding="utf-8")


class AQUA_OT_camera(bpy.types.Operator):
    bl_idname, bl_label = "aqua.camera", "切換鏡位"
    bl_description = "切換到此攝影機（360環繞：按空白鍵播放旋轉）"
    index: bpy.props.IntProperty()

    def execute(self, context):
        sc, f0 = context.scene, CFG["spin_start"]
        if self.index < 6:
            sc.frame_start, sc.frame_end = 1, 5
            sc.frame_set(self.index)
        else:                                                              # 360°：按空白鍵即時播放
            sc.frame_start, sc.frame_end = f0, f0 + CFG["spin_frames"] - 1
            sc.frame_set(f0)
        sc.camera = sc.objects[CAMERAS[self.index][0]]
        for a in context.screen.areas:
            if a.type == "VIEW_3D":
                frame_view(context.window, a)
        return {"FINISHED"}


class AQUA_OT_render(bpy.types.Operator):
    bl_idname, bl_label = "aqua.render", "渲染"
    bl_description = "渲染並存到 output 資料夾"
    quality: bpy.props.StringProperty(default="preview")
    everything: bpy.props.BoolProperty(default=False)

    def execute(self, context):
        sc = context.scene
        apply_quality(sc, self.quality)
        if self.everything:
            sc.frame_start, sc.frame_end = 1, 5
            sc.render.filepath = str(OUTPUT / self.quality / "shot_#")
            bpy.ops.render.render("INVOKE_DEFAULT", animation=True)
        else:
            sc.render.filepath = str(OUTPUT / self.quality / f"{sc.camera.name[4:]}_{time.strftime('%H%M%S')}.png")
            bpy.ops.render.render("INVOKE_DEFAULT", write_still=True)
        return {"FINISHED"}


class AQUA_PT_panel(bpy.types.Panel):
    bl_idname, bl_label = "AQUA_PT_panel", "AQUA ETERNAL 永恆之藍"
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "AQUA ETERNAL"

    @classmethod
    def poll(cls, context):
        return CAMERAS[1][0] in context.scene.objects

    def draw(self, context):
        lay, sc = self.layout, context.scene
        grid = lay.grid_flow(row_major=True, columns=2, even_columns=True)
        for i, (name, label, *_) in CAMERAS.items():
            grid.operator("aqua.camera", text=label, icon="VIEW_CAMERA", depress=sc.camera == sc.objects.get(name)).index = i
        row = lay.row(align=True)
        for mode, text in (("SOLID", "編輯"), ("RENDERED", "即時渲染")):
            row.prop_enum(context.space_data.shading, "type", mode, text=text)
        playing = context.screen.is_animation_playing
        row.operator("screen.animation_play", text="停止" if playing else "播放", icon="PAUSE" if playing else "PLAY")
        col = lay.column(align=True)
        for ctrl, axis, text in (("CTRL_CAMERA_ORBIT", 2, "鏡頭環繞"), ("CTRL_LIGHTS", 2, "燈光環繞"), ("CTRL_LID", 0, "盒蓋開合")):
            if ctrl in sc.objects:
                col.prop(sc.objects[ctrl], "rotation_euler", index=axis, text=text)
        if sc.camera and sc.camera.type == "CAMERA":
            row = lay.row(align=True)
            row.prop(sc.camera.data.dof, "use_dof", text="景深", toggle=True)
            row.prop(sc.camera.data.dof, "aperture_fstop", text="光圈 f/")
        for q, text in (("preview", "預覽 720p"), ("final", "正式 4K")):
            row = lay.row(align=True)
            for every, tail in ((False, "此鏡位"), (True, "全部五張")):
                op = row.operator("aqua.render", text=f"{text}・{tail}")
                op.quality, op.everything = q, every


def frame_view(win, area):
    """切到攝影機視角：畫框盡量放大，且不被側邊面板遮住。"""
    rv = area.spaces.active.region_3d
    rv.view_perspective = "CAMERA"
    region = next(r for r in area.regions if r.type == "WINDOW")
    side = next((r.width for r in area.regions if r.type == "UI"), 0)
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.view3d.view_center_camera()
    keep = max(1 - 2 * side / max(region.width, 1), 0.4)
    rv.view_camera_zoom = 50 * ((math.sqrt(2) + rv.view_camera_zoom / 50) * math.sqrt(keep) - math.sqrt(2))


def show_panel():
    """開檔後直接翻到「AQUA ETERNAL」分頁。"""
    for win in bpy.context.window_manager.windows:
        for a in win.screen.areas:
            if a.type == "VIEW_3D":
                a.spaces.active.show_region_ui = True
                frame_view(win, a)
                for r in a.regions:
                    if r.type == "UI":
                        try:
                            r.active_panel_category = "AQUA ETERNAL"
                        except (AttributeError, TypeError):
                            pass                                           # 介面尚未畫出或舊版不支援：分頁仍在側邊欄可點


def register_ui():
    for c in (AQUA_OT_camera, AQUA_OT_render, AQUA_PT_panel):
        if hasattr(bpy.types, c.__name__):
            bpy.utils.unregister_class(getattr(bpy.types, c.__name__))
        bpy.utils.register_class(c)


def show_progress():
    """Blender 5.x 背景渲染不顯示進度，這裡補上一行即時更新（4.5 LTS 會自行顯示）。"""
    last = [0.0]

    def tick(stats, _=None):
        m = re.search(r"Sample (\d+)/(\d+)", str(stats))
        if "Finished" in str(stats):
            print("\r" + " " * 70 + "\r", end="", flush=True)
        elif m and time.time() - last[0] > 2:
            last[0] = time.time()
            left = re.search(r"Remaining: ([\d:]+)", str(stats))
            print(f"\r       {STATUS[0]}取樣 {m[1]}/{m[2]}" + (f"，此張剩餘約 {left[1]}" if left else "") + "      ", end="", flush=True)
    if bpy.app.version >= (5, 0, 0):
        bpy.app.handlers.render_stats.append(tick)


def main():
    if bpy.app.version < (4, 5, 0):
        sys.exit(f"[AQUA] 需要 Blender 4.5 以上（目前 {bpy.app.version_string}）")
    if "--" not in sys.argv:                                               # 從文字編輯器執行
        old = bpy.data.scenes.get(PROJECT)
        if old:                                                            # 重複執行：先移除上一次產生的場景物件
            old.name = PROJECT + "_old"
            bpy.data.batch_remove([*old.objects, *old.collection.children])
        scene = build_scene(new_file=False)
        if old:
            bpy.data.scenes.remove(old)
        setup_device(scene)
        register_ui()
        bpy.app.timers.register(show_panel, first_interval=0.5)
        return
    ap = argparse.ArgumentParser(prog="aqua_eternal.py")
    ap.add_argument("mode", choices=("build", "still", "turntable", "open"))
    ap.add_argument("--quality", choices=("preview", "final"), default="final")
    ap.add_argument("--cams", help="例如 1,2,5")
    ap.add_argument("--res", type=lambda s: tuple(int(v) for v in s.lower().split("x")), help="例如 1920x1080")
    ap.add_argument("--samples", type=int)
    ap.add_argument("--step", type=int, default=1, help="360 序列每隔幾格渲染一張")
    ap.add_argument("--device", choices=("auto", "cpu"), default="auto")
    ap.add_argument("--rebuild", action="store_true", help="重新建立場景（原檔自動備份）")
    ap.add_argument("--force", action="store_true", help="重畫已完成的圖")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if args.mode == "open":
        register_ui()
        setup_device(bpy.context.scene, args.device)
        bpy.app.timers.register(show_panel, first_interval=0.5)
        return
    if args.mode == "build" and BLEND.is_file() and not args.rebuild:
        log(f"場景已存在，未變更：{BLEND.name}")
        return
    scene = ensure_scene(args.rebuild)
    if args.mode != "build":
        setup_device(scene, args.device)
        show_progress()
        (render_stills if args.mode == "still" else render_spin)(scene, args)


if __name__ == "__main__":
    main()
