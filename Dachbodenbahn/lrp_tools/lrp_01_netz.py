"""Schritt 1: Gleisnetz aus den Ebenen lesen, Mittellinien zu Strängen verbinden, Probleme listen.
Aufruf:  blender -b -P lrp_01_netz.py -- config.json
Ergebnis in <ausgabe>/:  netz.blend (Ansicht), staenge.csv, stuecke.csv, knoten.csv, probleme.csv, bericht.txt
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, json, math, re, collections, datetime
from mathutils import Matrix, Vector
from lrp_common import *

cfg = lade_config(); aus = cfg["ausgabe"]; os.makedirs(aus, exist_ok=True)
ML = json.load(open(os.path.join(aus, "mittellinien.json"), encoding="utf-8"))
tabelle = ML["tabelle"]
regeln_aus = lies_csv(cfg["ausschluss"]); regeln_kl = lies_csv(cfg["klassen"])
T_VER, T_FLEX, T_ANG, T_DZ, T_EX, T_PB = cfg["verbindung_mm"], cfg["flex_luecke_mm"], cfg["winkel_grad"], cfg["hoehe_mm"], cfg["exakt_mm"], cfg["prellbock_mm"]

# ------------------------------------------------------------ Stücke aus dem Master lesen
bpy.ops.wm.open_mainfile(filepath=cfg["master"])
blender_version = ".".join(str(x) for x in bpy.app.version)
reg_g = re.compile(cfg["gleis_collection_regex"], re.I); reg_p = re.compile(cfg["prellbock_collection_regex"], re.I)
roh = []; prellboecke = []; ohne_mittellinie = collections.Counter()
def aufnehmen(o, W, grp):
    pc = o.instance_collection
    M = W @ o.matrix_world @ Matrix.Translation(-Vector(pc.instance_offset))
    if reg_p.search(pc.name):
        prellboecke.append(np.array(M.translation) * 1000)
    elif pc.name in tabelle:
        roh.append({"ebene": grp, "name": o.name, "coll": pc.name, "mat": np.array(M)})
    elif not re.search(r"grund|boden|dach|oberfl|stütz|raum|brücke", pc.name, re.I):
        ohne_mittellinie[(grp, pc.name)] += 1
for m in bpy.data.objects:
    if m.library is None and m.instance_type == "COLLECTION" and m.instance_collection and reg_g.search(m.instance_collection.name):
        c = m.instance_collection; Wm = m.matrix_world @ Matrix.Translation(-Vector(c.instance_offset))
        for o in c.all_objects:
            if o.instance_type == "COLLECTION" and o.instance_collection:
                grp = o.users_collection[0].name if o.users_collection else c.name
                aufnehmen(o, Wm, grp)
if not roh:   # Notbehelf: lokale Collections (zum Beispiel beim Start in einer Ebenen-Datei)
    for c in bpy.data.collections:
        if c.library is None and reg_g.search(c.name):
            for o in c.objects:
                if o.instance_type == "COLLECTION" and o.instance_collection:
                    aufnehmen(o, Matrix.Identity(4), c.name)

# doppelte Stücke (gleiche Lage und Art) entfernen
gesehen = {}; stuecke = []; doppelt = 0; doppelte_liste = []; doppelte_agg = {}
for p in roh:
    k = (p["coll"], tuple(np.round(p["mat"], 4).flatten()))
    if k in gesehen:
        doppelt += 1; q = gesehen[k]
        agg = doppelte_agg.setdefault((p["ebene"], q["ebene"]), [0, p["name"], q["name"], np.round(p["mat"][:3, 3] * 1000, 1)]); agg[0] += 1; continue
    gesehen[k] = p; stuecke.append(p)
for i, p in enumerate(stuecke):
    p["id"] = f'{p["ebene"]}|{p["name"]}'; p["aus"] = ausgeschlossen(regeln_aus, p["ebene"], p["name"])
    kl = [r["Klasse"] for r in regeln_kl if ausgeschlossen([r], p["ebene"], p["name"])]
    p["klasse"] = kl[-1] if kl else "gr"

# ------------------------------------------------------------ Linien (T-Abzweige lokal auftrennen)
def seg_dist(p, a, b):
    ab = b - a; t = np.clip(np.dot(p - a, ab) / (np.dot(ab, ab) + 1e-18), 0, 1); return np.linalg.norm(p - (a + t * ab))
lokal = {}
for cn, v in tabelle.items():
    L = [np.array(l, float) for l in v if len(l) >= 2]; neu = True
    while neu:
        neu = False
        for i, pl in enumerate(L):
            for e in (pl[0], pl[-1]):
                for j, q in enumerate(L):
                    if j == i: continue
                    ds = [seg_dist(e, q[k], q[k + 1]) for k in range(len(q) - 1)]; km = int(np.argmin(ds))
                    if ds[km] <= 0.0025 and np.linalg.norm(q[0] - e) > 0.0025 and np.linalg.norm(q[-1] - e) > 0.0025:
                        L[j] = np.vstack([q[:km + 1], e]); L.insert(j + 1, np.vstack([e, q[km + 1:]])); neu = True; break
                if neu: break
            if neu: break
    lokal[cn] = L
linien = []
for pi, p in enumerate(stuecke):
    for li, pl in enumerate(lokal[p["coll"]]):
        w = (np.c_[pl, np.ones(len(pl))] @ p["mat"].T)[:, :3]
        linien.append({"pts": w, "stueck": pi, "li": li, "ebene": p["ebene"], "coll": p["coll"], "name": p["name"], "id": p["id"], "aus": p["aus"]})
FLEX = re.compile(r"^(alt|Prf)\s*_?\s*\d+(\.\d+)?\s*(mm|cm)", re.I)
def ist_flex(l): return bool(FLEX.match(l["coll"])) or l["name"].startswith("gerade_")

# ------------------------------------------------------------ Enden und Verbindungen
E = []
for k, l in enumerate(linien):
    p = l["pts"]
    for w, (a, b) in ((0, (0, 1)), (1, (-1, -2))):
        d = p[a] - p[b]; d = d / (np.linalg.norm(d) + 1e-12); E.append({"k": k, "w": w, "pos": p[a], "aus": d})
pos = np.array([e["pos"] for e in E]); aus_d = np.array([e["aus"] for e in E]); eline = np.array([e["k"] for e in E])
estueck = np.array([linien[e["k"]]["stueck"] for e in E])
links = []; nachbar = collections.defaultdict(list); zelle = collections.defaultdict(list); C = 0.05
for i, x in enumerate(pos): zelle[tuple((x // C).astype(int))].append(i)
def winkel(i, j): return math.degrees(math.acos(max(-1, min(1, float(np.dot(aus_d[i], -aus_d[j]))))))
for i, x in enumerate(pos):
    c = (x // C).astype(int)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                for j in zelle.get((c[0] + dx, c[1] + dy, c[2] + dz), []):
                    if j <= i or eline[j] == eline[i]: continue
                    d = np.linalg.norm(pos[j] - x) * 1000
                    if d > T_FLEX: continue
                    ang = winkel(i, j); dzm = abs(pos[j][2] - x[2]) * 1000; ok = False
                    if d <= T_VER and ang <= T_ANG and dzm <= T_DZ: ok = True
                    elif ang <= 1.5 and dzm <= 1.5 and (ist_flex(linien[eline[i]]) or ist_flex(linien[eline[j]])):
                        v = pos[j] - x; ok = np.linalg.norm(v - np.dot(v, aus_d[i]) * aus_d[i]) * 1000 <= 2.0
                    if ok: links.append((i, j, d, ang, dzm)); nachbar[i].append(j); nachbar[j].append(i)
# Knoten (Union-Find); Enden desselben Stücks am selben Punkt gehören zusammen (Weichenanfang)
parent = list(range(len(E)))
def find(a):
    while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
    return a
for i, j, *_ in links: parent[find(i)] = find(j)
for i, x in enumerate(pos):
    c = (x // C).astype(int)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                for j in zelle.get((c[0] + dx, c[1] + dy, c[2] + dz), []):
                    if j > i and estueck[j] == estueck[i] and np.linalg.norm(pos[j] - x) * 1000 <= T_EX: parent[find(j)] = find(i)
knoten_enden = collections.defaultdict(list)
for i in range(len(E)): knoten_enden[find(i)].append(i)
prellbock_stuecke = set(cfg.get("prellbock_stuecke", []))
PB = np.array(prellboecke) if prellboecke else np.zeros((0, 3))
knoten = {}; knr = {}
for n, (r, es) in enumerate(sorted(knoten_enden.items(), key=lambda kv: (round(pos[kv[1][0]][0], 2), round(pos[kv[1][0]][1], 2))), 1):
    p = np.mean([pos[i] for i in es], axis=0) * 1000; ebenen = sorted({linien[E[i]["k"]]["ebene"] for i in es})
    ncnt = len({i for i in es})
    if ncnt == 1:
        i = es[0]; pb = len(PB) and float(np.min(np.linalg.norm(PB - p, axis=1))) <= T_PB
        typ = "Gleisende (Prellbock)" if pb or linien[E[i]["k"]]["coll"] in prellbock_stuecke else "loses Ende"
    elif ncnt == 2: typ = "Ebenenübergang" if len(ebenen) > 1 else "Anschluss"
    else: typ = "Verzweigung"
    knoten[r] = {"nr": n, "id": f"K{n:04d}", "typ": typ, "pos": p, "ebenen": ebenen, "enden": es}
    for i in es: knr[i] = r

# ------------------------------------------------------------ Probleme
for (e1, e2), (n, a, b, xyz) in doppelte_agg.items():
    art = "Collection mehrfach im Master verlinkt (Stücke nur einmal gezählt)" if e1 == e2 else "gleiche Stücke in zwei Collections (nur eines gezählt)"
    doppelte_liste.append([art, f"{e1}: {n} Stücke, z. B. {a}", f"{e2}: z. B. {b}", n, 0, 0, *xyz])
probleme = list(doppelte_liste)
for i, j, d, ang, dzm in links:
    if d > T_EX:
        typ = "Versatz 1.5-10 mm" if d <= T_VER else "Flexgleis-Lücke (kollinear)"
        probleme.append([typ, linien[E[i]["k"]]["id"], linien[E[j]["k"]]["id"], round(d, 1), round(ang, 1), round(dzm, 1), *np.round(pos[i] * 1000, 1)])
for r, kn in knoten.items():
    if kn["typ"] != "loses Ende": continue
    i = kn["enden"][0]; li = linien[E[i]["k"]]
    d = np.linalg.norm(pos - pos[i], axis=1) * 1000; d[estueck == estueck[i]] = 1e9
    best = None
    for j in np.argsort(d)[:12]:
        if d[j] > T_FLEX: break
        if winkel(i, j) <= T_ANG and abs(pos[j][2] - pos[i][2]) * 1000 <= T_DZ: best = j; break
    j = best if best is not None else int(np.argmin(d))
    typ = "Verdacht 10-45 mm (Richtung und Höhe passen)" if best is not None else ("nahe, aber Richtung oder Höhe passt nicht" if d[j] <= T_FLEX else "kein Anschluss (über 45 mm)")
    kn["problem"] = typ
    probleme.append([typ, li["id"], linien[E[j]["k"]]["id"], round(float(d[j]), 1), round(winkel(i, j), 1), round(abs(pos[j][2] - pos[i][2]) * 1000, 1), *np.round(pos[i] * 1000, 1)])

# ------------------------------------------------------------ Stränge
besucht = set(); straenge = []
def knoten_von(k, w): return knr[2 * k + w]
def weiter(k, w):
    """Vom Ende w der Linie k aus: (Linie, Einstiegsende) der Fortsetzung, wenn der Knoten genau zwei Enden hat."""
    kn = knoten[knoten_von(k, w)]
    if len(kn["enden"]) != 2: return None
    anders = [i for i in kn["enden"] if i != 2 * k + w]
    return (E[anders[0]]["k"], E[anders[0]]["w"]) if anders else None
for k0 in range(len(linien)):
    if k0 in besucht: continue
    kette = [(k0, 0)]; besucht.add(k0)            # (Linie, Richtung: 0 = vom Anfang zum Ende, 1 = rückwärts)
    k, d = k0, 0                                   # nach vorn
    while True:
        nx = weiter(k, 1 if d == 0 else 0)
        if nx is None or nx[0] in besucht: break
        k, w_ein = nx; d = 0 if w_ein == 0 else 1; kette.append((k, d)); besucht.add(k)
    k, d = k0, 0                                   # nach hinten
    while True:
        nx = weiter(k, 0 if d == 0 else 1)
        if nx is None or nx[0] in besucht: break
        k, w_ein = nx; d = 1 if w_ein == 0 else 0
        # Linie k wird vom Einstiegsende w_ein aus in Gegenrichtung der Kette durchlaufen
        kette.insert(0, (k, 0 if w_ein == 1 else 1)); besucht.add(k); d = 0 if w_ein == 1 else 1
    straenge.append(kette)
def ordne(kette):
    return min(tuple(np.round(linien[k]["pts"][0][:2] * 1000, 0)) for k, d in kette)
straenge.sort(key=ordne)
poly_aus = []; zeilen_st = []; zeilen_stk = []
for si, kette in enumerate(straenge, 1):
    sid = f"S{si:03d}"; teile = []
    for k, d in kette:
        p = linien[k]["pts"].copy()
        teile.append(p if d == 0 else p[::-1])
    for a in range(len(teile) - 1):                 # Lücken bis zur Verbindungsgrenze schliessen
        g = np.linalg.norm(teile[a][-1] - teile[a + 1][0]) * 1000
        if 0 < g <= T_VER:
            m = (teile[a][-1] + teile[a + 1][0]) / 2; teile[a][-1] = m; teile[a + 1][0] = m
    poly = np.vstack([teile[0]] + [t[1:] if np.linalg.norm(t[0] - poly_p[-1]) < 1e-9 else t for t, poly_p in zip(teile[1:], teile[:-1])])
    laenge = float(np.linalg.norm(np.diff(poly, axis=0), axis=1).sum()) * 1000
    k_a, d_a = kette[0]; k_b, d_b = kette[-1]
    von = knoten[knoten_von(k_a, 0 if d_a == 0 else 1)]; nach = knoten[knoten_von(k_b, 1 if d_b == 0 else 0)]
    namen = [linien[k]["name"] for k, d in kette]; ebenen = sorted({linien[k]["ebene"] for k, d in kette})
    klassen = sorted({stuecke[linien[k]["stueck"]]["klasse"] for k, d in kette}); aus_anteil = sum(1 for k, d in kette if linien[k]["aus"]) / len(kette)
    poly_aus.append((sid, poly, ebenen, namen, laenge, von, nach, aus_anteil, klassen))
    zeilen_st.append([sid, ", ".join(ebenen), round(laenge), len(kette), von["id"], von["typ"], nach["id"], nach["typ"], namen[0], namen[-1], f"{aus_anteil:.0%}", ", ".join(klassen)])
    for k, d in kette: linien[k]["strang"] = sid
st_von_stueck = collections.defaultdict(set)
for l in linien: st_von_stueck[l["stueck"]].add(l.get("strang", ""))
for pi, p in enumerate(stuecke):
    zeilen_stk.append([p["ebene"], p["name"], p["coll"], ", ".join(sorted(st_von_stueck[pi])), p["klasse"], "ja" if p["aus"] else ""])

# ------------------------------------------------------------ Dateien
schreibe_csv(os.path.join(aus, "staenge.csv"), ["Strang", "Ebene(n)", "Länge mm", "Anzahl Linien", "Von Knoten", "Von Typ", "Nach Knoten", "Nach Typ", "Erstes Stück", "Letztes Stück", "ausser Betrieb", "Klasse(n)"], zeilen_st)
schreibe_csv(os.path.join(aus, "stuecke.csv"), ["Ebene", "Objekt", "Gleisstück", "Strang/Stränge", "Klasse", "ausser Betrieb"], zeilen_stk)
schreibe_csv(os.path.join(aus, "knoten.csv"), ["Knoten", "Typ", "Ebene(n)", "X mm", "Y mm", "Z mm", "Anzahl Enden", "Problem"],
             [[k["id"], k["typ"], ", ".join(k["ebenen"]), *np.round(k["pos"], 1), len(k["enden"]), k.get("problem", "")] for k in sorted(knoten.values(), key=lambda k: k["nr"])])
schreibe_csv(os.path.join(aus, "probleme.csv"), ["Art", "Gleis A", "Gleis B (nächstes Ende)", "Abstand mm", "Winkel °", "Höhenunterschied mm", "X mm", "Y mm", "Z mm"], sorted(probleme, key=lambda r: (r[0], r[3])))

# Ansicht als eigene Blender-Datei
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.unit_settings.length_unit = "MILLIMETERS"
def mat(name, farbe):
    m = bpy.data.materials.new(name); m.diffuse_color = farbe; return m
mats = {"Gleisende (Prellbock)": mat("Gleisende", (.1, .3, 1, 1)), "loses Ende": mat("loses Ende", (.9, .05, .05, 1)), "Verzweigung": mat("Verzweigung", (.1, .7, .1, 1)),
        "Ebenenübergang": mat("Ebenenübergang", (.6, .2, .8, 1)), "Anschluss": mat("Anschluss", (.7, .7, .7, 1))}
wurzel = bpy.data.collections.new("LRP Netz"); sc.collection.children.link(wurzel); unter = {}
for sid, poly, ebenen, namen, laenge, von, nach, aus_anteil, klassen in poly_aus:
    key = ebenen[0] if len(ebenen) == 1 else "mehrere Ebenen"
    if key not in unter: unter[key] = bpy.data.collections.new(f"Stränge {key}"); wurzel.children.link(unter[key])
    cu = bpy.data.curves.new(sid, "CURVE"); cu.dimensions = "3D"; sp = cu.splines.new("POLY"); sp.points.add(len(poly) - 1)
    for i, q in enumerate(poly): sp.points[i].co = (q[0], q[1], q[2], 1)
    ob = bpy.data.objects.new(sid, cu); unter[key].objects.link(ob)
    ob["Ebenen"] = ", ".join(ebenen); ob["Länge_mm"] = round(laenge); ob["Stücke"] = ", ".join(namen)[:900]; ob["von"] = von["id"]; ob["nach"] = nach["id"]; ob["ausser_Betrieb"] = f"{aus_anteil:.0%}"; ob["Klassen"] = ", ".join(klassen)
kcol = bpy.data.collections.new("LRP Knoten"); sc.collection.children.link(kcol)
s = 0.003; V = [(-s, -s, -s), (s, -s, -s), (s, s, -s), (-s, s, -s), (-s, -s, s), (s, -s, s), (s, s, s), (-s, s, s)]; F = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
for kn in knoten.values():
    if kn["typ"] == "Anschluss": continue
    nm = f'{kn["id"]} {kn["typ"]}' + (f' ({kn["problem"][:12]})' if "problem" in kn else "")
    me = bpy.data.meshes.new(nm); me.from_pydata(V, [], F); me.update(); me.materials.append(mats[kn["typ"]])
    ob = bpy.data.objects.new(nm, me); ob.location = tuple(kn["pos"] / 1000); kcol.objects.link(ob); ob["Ebenen"] = ", ".join(kn["ebenen"])
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(aus, "netz.blend"))

z = collections.Counter(k["typ"] for k in knoten.values()); pz = collections.Counter(p[0] for p in probleme)
bericht = [f"LRP Schritt 1  {datetime.datetime.now():%Y-%m-%d %H:%M}  Blender {blender_version} (Mittellinien mit {'.'.join(str(x) for x in ML['blender'])})",
           f"Master: {cfg['master']}", f"Gleisstücke: {len(stuecke)} (doppelte entfernt: {doppelt}), Linien: {len(linien)}, davon ausser Betrieb: {sum(1 for p in stuecke if p['aus'])}",
           f"Prellbock-Objekte: {len(prellboecke)}", f"Verbindungen: {len(links)}, Knoten: {len(knoten)}  {dict(z)}", f"Stränge: {len(straenge)}",
           f"Probleme: {dict(pz)}"]
if ohne_mittellinie: bericht.append("Stücke ohne Mittellinie: " + "; ".join(f"{g}/{c} x{n}" for (g, c), n in ohne_mittellinie.items()))
open(os.path.join(aus, "bericht.txt"), "w", encoding="utf-8").write("\n".join(bericht) + "\n")
print("\n".join(bericht))
