# -*- coding: utf-8 -*-
"""模型驗證：改過參數後可執行，確認商品仍可用於正式渲染。
blender -b AQUA_ETERNAL_V1.blend -P tests/verify_scene.py        （任何一項不合格會以錯誤碼結束）
"""
import math
import sys

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree

S = bpy.context.scene
fails = []


def check(label, ok, info=""):
    print(f"[{'通過' if ok else '失敗'}] {label}{'：' + str(info) if info != '' else ''}")
    if not ok:
        fails.append(label)


def world_mesh(ob):
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    v = [ob.matrix_world @ p.co for p in me.vertices]
    f = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    return v, f


def tree(ob):
    return BVHTree.FromPolygons(*world_mesh(ob), epsilon=0.0)


def closed(f):
    count = {}
    for p in f:
        for a, b in zip(p, p[1:] + p[:1]):
            count[(a, b)] = count.get((a, b), 0) + 1
    return all(c == 1 and (b, a) in count for (a, b), c in count.items())


def volume(v, f):
    return sum(v[p[0]].dot(v[p[i]].cross(v[p[i + 1]])) / 6 for p in f for i in range(1, len(p) - 1))


S.frame_set(1)
ob = S.objects

# 1. 寶石：57 個平整切面、封閉實體（折射與體積吸收的前提）
gem = ob["AE_Gem_Aquamarine"]
co = np.array([v.co for v in gem.data.vertices]) * 1000
dev = max(np.abs((co[list(p.vertices)] - co[p.vertices[0]]) @ np.array(p.normal)).max() for p in gem.data.polygons)
check("寶石切面數", len(gem.data.polygons) == 57, len(gem.data.polygons))
check("切面平整度 (mm)", dev < 1e-3, f"最大偏差 {dev:.1e}")
v, f = world_mesh(gem)
vol = volume(v, f) * 1e9
check("寶石為封閉實體", closed(f) and vol > 0, f"{vol:.0f} mm³ ≈ {vol * 2.72 / 200:.1f} 克拉")

# 2. 其餘商品網格皆封閉、法線朝外
bad = []
for o in S.objects:
    if o.type == "MESH" and o.name.startswith(("AE_Setting", "AE_Link_R_001", "AE_Clasp", "AE_Hanger", "AE_Box", "AE_Lid", "AE_Plinth")):
        v, f = world_mesh(o)
        if not closed(f) or volume(v, f) <= 0:
            bad.append(o.name)
check("商品網格封閉", not bad, bad or "全部")

# 3. 項鍊：相鄰鍊節互相扣住（環繞數 ±1）且無任何穿插
links = {s: sorted((o for o in S.objects if o.name.startswith(f"AE_Link_{s}_")), key=lambda o: o.name) for s in "RL"}
seg = 14
base = np.array([v.co for v in links["R"][0].data.vertices]).reshape(-1, seg, 3).mean(axis=1)


def ring(o):
    m = np.array(o.matrix_world)
    return base @ m[:3, :3].T + m[:3, 3]


def linking(a, b):
    """高斯環繞數：0 = 沒扣住，±1 = 確實穿過彼此。"""
    da, db = np.roll(a, -1, 0) - a, np.roll(b, -1, 0) - b
    ma, mb = a + da / 2, b + db / 2
    r = ma[:, None] - mb[None]
    n = np.einsum("ijk,ijk->ij", r, np.cross(da[:, None], db[None]))
    return (n / np.linalg.norm(r, axis=2) ** 3).sum() / 4 / math.pi


loose, hit, trees = [], [], {o.name: tree(o) for s in "RL" for o in links[s]}
for s in "RL":
    for a, b in zip(links[s], links[s][1:]):
        if abs(abs(linking(ring(a), ring(b))) - 1) > 0.15:
            loose.append(b.name)
        if trees[a.name].overlap(trees[b.name]):
            hit.append(b.name)
    ends = ((links[s][0], f"AE_Setting_Eyelet_{s}"), (links[s][-1], "AE_Clasp_Ring"))
    for o, other in ends:
        if trees[o.name].overlap(tree(ob[other])):
            hit.append(f"{o.name}×{other}")
    pin = tree(ob[f"AE_Hanger_Pin{s}"])
    hit += [f"{o.name}×掛點" for o in links[s] if trees[o.name].overlap(pin)]
total = sum(len(x) for x in links.values())
check("鍊節互相扣合", not loose, loose or f"{total} 節")
check("鍊節無穿插", not hit, hit or "含吊環、扣頭與掛點")
check("鍊節各自獨立", len({o.name for s in "RL" for o in links[s]}) == total and links["R"][0].data.users == total, "共用 1 份網格")

# 盒蓋：由全開到闔上，除了鉸鏈以外不碰到任何零件
lid, hit = ob["CTRL_LID"], []
opened = lid.rotation_euler.x
fixed = {n: tree(ob[n]) for n in ("AE_Box_Base", "AE_Box_Trim", "AE_Box_Cushion_Front", "AE_Box_Cushion_Back", "AE_Plinth")}
for k in (1.0, 0.5, 0.1, 0.03, 0.0):
    lid.rotation_euler.x = opened * k
    bpy.context.view_layer.update()
    for n in ("AE_Lid_Shell", "AE_Lid_Trim", "AE_Lid_Lining", "AE_Logo_EN", "AE_Logo_ZH"):
        t = tree(ob[n])
        hit += [f"{n}×{m}@{math.degrees(opened * k):.0f}°" for m, other in fixed.items() if t.overlap(other)]
lid.rotation_euler.x = opened
check("盒蓋可完整開合", not hit, hit or f"{math.degrees(opened):.0f}° → 0°")

# 4. 鏡位：1–5 格自動切換、主體在畫面內且未被遮擋
dg = bpy.context.evaluated_depsgraph_get()
seen = set()
for i in range(1, 6):
    S.frame_set(i)
    cam = S.camera
    seen.add(cam.name)
    subject = ob["AE_Lid_Lining" if i == 5 else "AE_Gem_Aquamarine"]
    pts = [world_to_camera_view(S, cam, subject.matrix_world @ Vector(c)) for c in subject.bound_box]
    lo, hi = min(min(p.x, p.y) for p in pts), max(max(p.x, p.y) for p in pts)
    d = cam.data
    axis = -cam.matrix_world.col[2].xyz.normalized()
    depth = lambda p: (p - cam.matrix_world.translation).dot(axis) * 1000
    focus = depth(d.dof.focus_object.matrix_world.translation)
    want = depth(ob["AE_Logo_EN"].matrix_world.translation if i == 5 else gem.matrix_world.translation - Vector((0, 0.0012, 0)))
    dof = 2 * d.dof.aperture_fstop * 0.02 * (focus / d.lens) ** 2          # 景深（依 Cycles 鏡頭模型，模糊圈 0.02 mm）
    mid = sum((subject.matrix_world @ Vector(c) for c in subject.bound_box), Vector()) / 8
    org = cam.matrix_world.translation
    got = S.ray_cast(dg, org, (mid - org).normalized())[4]
    group = ("AE_Lid", "AE_Logo", "AE_Pile") if i == 5 else ("AE_Gem", "AE_Setting")
    h = max(p.y for p in pts) - min(p.y for p in pts)
    check(f"鏡位 {i} {cam.name}", lo > 0 and hi < 1 and got is not None and got.name.startswith(group) and d.dof.use_dof and abs(focus - want) < dof / 2,
          f"主體占畫面高 {h * 100:.0f}%、f/{d.dof.aperture_fstop:g}、對焦 {focus:.0f} mm（偏差 {abs(focus - want):.1f}、景深 {dof:.1f}）")
check("五組鏡位互不相同", len(seen) == 5)

# 5. 360°：旋轉完整一圈、水波首尾無縫
f0, n = 101, 120
ctrl = ob["CTRL_PRODUCT"]
ang = []
for fr in (f0, f0 + n // 2, f0 + n):
    S.frame_set(fr)
    ang.append(round(math.degrees(ctrl.matrix_world.to_euler().z)) % 360)
check("360° 旋轉", ang == [0, 180, 0] and S.camera.name == "CAM_360", ang)


def water(fr):
    S.frame_set(fr)
    ev = ob["AE_Water"].evaluated_get(bpy.context.evaluated_depsgraph_get())
    a = np.empty(len(ev.data.vertices) * 3, "f")
    ev.data.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)[:, 2] * 1000


w0, w1, wm = water(f0), water(f0 + n), water(f0 + 10)
check("水波循環無縫", np.abs(w0 - w1).max() < 1e-3 and np.abs(w0 - wm).max() > 0.02, f"{len(w0)} 頂點、最大波高 {w0.max():.2f} mm")

# 6. 檔案自足：字型已打包、沒有遺失的外部檔
S.frame_set(1)
miss = [f.name for f in bpy.data.fonts if f.filepath not in ("<builtin>", "") and not f.packed_file] + [i.name for i in bpy.data.images if i.source == "FILE" and not i.packed_file]
check("檔案自足", not miss, miss or "字型已包進 .blend")
print("結果：" + ("全部通過" if not fails else f"{len(fails)} 項失敗 → {fails}"))
sys.exit(1 if fails else 0)
