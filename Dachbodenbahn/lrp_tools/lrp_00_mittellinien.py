"""Schritt 0: Mittellinien aller Gleisstücke aus Schienen2.blend (und Schienen.blend) lesen.
Aufruf:  blender -b -P lrp_00_mittellinien.py -- config.json
Ergebnis: <ausgabe>/mittellinien.json
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, json, math, re, collections
from mathutils import Vector
from mathutils.geometry import interpolate_bezier
from lrp_common import *

cfg = lade_config()
os.makedirs(cfg["ausgabe"], exist_ok=True)

def norm(n):
    t = n.split(".", 1)[1] if "." in n else n
    return re.sub(r"[\s._]+", "", t).lower()

def kette_mesh(o):
    me = o.data; W = o.matrix_world; adj = collections.defaultdict(list)
    for e in me.edges:
        a, b = e.vertices; adj[a].append(b); adj[b].append(a)
    if not me.edges:
        return [[list(W @ v.co) for v in me.vertices]] if len(me.vertices) >= 2 else []
    gesehen = set(); linien = []
    for s in [v for v in adj if len(adj[v]) == 1] or [next(iter(adj))]:
        if s in gesehen: continue
        pfad = [s]; gesehen.add(s); cur = s
        while True:
            nxt = [n for n in adj[cur] if n not in gesehen]
            if not nxt: break
            cur = nxt[0]; gesehen.add(cur); pfad.append(cur)
        linien.append([list(W @ me.vertices[i].co) for i in pfad])
    return linien

def polylinien(o, n=24):
    if o.type == "MESH":
        return kette_mesh(o)
    W = o.matrix_world; res = []
    for s in o.data.splines:
        if s.type == "BEZIER":
            bp = s.bezier_points
            if len(bp) < 2: continue
            pts = []
            for i in range(len(bp) - 1):
                seg = interpolate_bezier(bp[i].co, bp[i].handle_right, bp[i + 1].handle_left, bp[i + 1].co, n)
                pts += seg if i == 0 else seg[1:]
        else:
            pts = [Vector(p.co.xyz) for p in s.points]
            if len(pts) < 2: continue
        res.append([list(W @ p) for p in pts])
    return res

def bogen(R, grad, vorzeichen=1, n=24):
    th = math.radians(grad)
    return [[R * math.sin(th * i / n) / 1000, vorzeichen * R * (1 - math.cos(th * i / n)) / 1000, 0.0] for i in range(n + 1)]

# ---------------- Schienen2.blend ----------------
bpy.ops.wm.open_mainfile(filepath=cfg["schienen2"])
version = list(bpy.data.version)
ml = bpy.data.collections["Mittellinien"]; msuf = collections.defaultdict(list)
for o in ml.objects:
    if o.type in ("CURVE", "MESH"): msuf[norm(o.name)].append(o.name)
ueberspringen = {"Mittellinien", "LRP simpel", "Collection", "Collection 140", "Hauptsignal"}
tabelle = {}; quelle = {}
for col in bpy.data.collections:
    if col.name in ueberspringen: continue
    namen = set()
    for o in col.all_objects:
        if o.name.startswith(("Schienen.", "Schotter.")) and norm(o.name) in msuf: namen.update(msuf[norm(o.name)])
        for m in o.modifiers:
            if m.type == "CURVE" and m.object and m.object.type == "CURVE": namen.add(m.object.name)
        if o.type == "CURVE": namen.add(o.name)
    linien = []
    for nm in sorted(namen):
        ob = bpy.data.objects.get(nm)
        if ob and ob.type in ("CURVE", "MESH"): linien += polylinien(ob)
    if linien: tabelle[col.name] = linien; quelle[col.name] = "Mittellinie aus Schienen2"

def schienen_x(cn):
    c = bpy.data.collections[cn]
    r = [o for o in c.all_objects if o.name.startswith("Schien") and o.type == "MESH"]
    pts = [o.matrix_world @ Vector(b) for o in r for b in o.bound_box]
    return min(p.x for p in pts), max(p.x for p in pts)

for cn in cfg["gerade_aus_schienen"]:
    if cn in bpy.data.collections:
        x0, x1 = schienen_x(cn); tabelle[cn] = [[[x0, 0, 0], [x1, 0, 0]]]; quelle[cn] = "Gerade aus Schienen-Geometrie"
tabelle["40 3912"] = [bogen(431, 22.5, -1)]; quelle["40 3912"] = "Bogen R431, 22.5°"
c18 = 105.0 * math.cos(math.radians(18)) / 1000; s18 = 105.0 * math.sin(math.radians(18)) / 1000
tabelle["6162"] = [[[-0.1, 0, 0], [0.1, 0, 0]], [[-c18, -s18, 0], [c18, s18, 0]]]; quelle["6162"] = "Kreuzung 200/210 mm, 18°"
tabelle["Prf_R1100_1°"] = [bogen(1100, 1)]; quelle["Prf_R1100_1°"] = "Bogen R1100, 1°"
l57 = [[[0, 0, 0], [0.204, 0, 0]]]
for nm in ("Mittellinie.6057b", "Mittellinie.6057c"):
    l57 += polylinien(bpy.data.objects[nm])
tabelle["6057"] = l57; quelle["6057"] = "Gerade 0-204 mm, Zweige 6057b/c"
for neu, src in cfg["alias"].items():
    if src in tabelle: tabelle[neu] = tabelle[src]; quelle[neu] = f"gleich wie {src}"

# ---------------- Schienen.blend (alte Bibliothek) ----------------
if os.path.exists(cfg.get("schienen_alt", "")):
    bpy.ops.wm.open_mainfile(filepath=cfg["schienen_alt"])
    def bbox(objs):
        pts = [o.matrix_world @ Vector(b) for o in objs for b in o.bound_box]
        return (min(p.x for p in pts), max(p.x for p in pts), min(p.y for p in pts), max(p.y for p in pts))
    kandidaten = [o for o in bpy.data.objects if o.type in ("CURVE", "MESH") and (o.name.startswith("BL|") or o.name.startswith("Mittel"))]
    def punkte(o):
        W = o.matrix_world
        if o.type == "MESH": return [list(W @ v.co) for v in o.data.vertices]
        s = max(o.data.splines, key=lambda s: max(len(s.points), len(s.bezier_points)))
        if s.type == "BEZIER": return [list(W @ p.co) for p in s.bezier_points]
        return [list(W @ Vector(p.co.xyz)) for p in s.points]
    for cn in cfg["aus_altem_schienen"]:
        c = bpy.data.collections.get(cn)
        if not c: continue
        rails = [o for o in c.all_objects if o.type == "MESH"]; rb = bbox(rails)
        for o in kandidaten:
            if o in rails: continue
            cb = bbox([o])
            if cb[0] >= rb[0] - .003 and cb[1] <= rb[1] + .003 and cb[2] >= rb[2] - .003 and cb[3] <= rb[3] + .003 and (cb[1] - cb[0]) > .5 * (rb[1] - rb[0]):
                tabelle[cn] = [punkte(o)]; quelle[cn] = "aus Schienen.blend"; break

json.dump({"blender": version, "tabelle": tabelle, "quelle": quelle}, open(os.path.join(cfg["ausgabe"], "mittellinien.json"), "w"))
print(f"LRP 00: {len(tabelle)} Gleisstücke mit Mittellinie -> {os.path.join(cfg['ausgabe'], 'mittellinien.json')}")
