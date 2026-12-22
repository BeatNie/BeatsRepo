"""Gemeinsame Funktionen für die LRP-Werkzeuge (Blender 5.x, numpy)."""
import sys, os, json, math, re, csv, collections
import numpy as np

def config_pfad():
    a = sys.argv
    rest = a[a.index("--") + 1:] if "--" in a else a[1:]
    return os.path.abspath(rest[0] if rest else "config.json")

def lade_config(pfad=None):
    pfad = pfad or config_pfad()
    base = os.path.dirname(pfad)
    cfg = json.load(open(pfad, encoding="utf-8"))
    for k in ("master", "schienen2", "schienen_alt", "ausgabe", "ausschluss", "klassen"):
        if k in cfg and not os.path.isabs(cfg[k]):
            cfg[k] = os.path.normpath(os.path.join(base, cfg[k]))
    cfg["_base"] = base
    return cfg

def lies_csv(pfad):
    if not os.path.exists(pfad):
        return []
    with open(pfad, encoding="utf-8-sig", newline="") as f:
        zeilen = [z for z in csv.reader(f, delimiter=";") if z and not z[0].startswith("#")]
    if not zeilen:
        return []
    kopf = [k.strip() for k in zeilen[0]]
    return [dict(zip(kopf, [x.strip() for x in z])) for z in zeilen[1:]]

def schreibe_csv(pfad, kopf, zeilen):
    with open(pfad, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(kopf)
        for z in zeilen:
            w.writerow(z)

def namens_bereich(text):
    """'6122.012-6122.030' -> (prefix, 12, 30); sonst None."""
    m = re.match(r"^(.*?)(\d+)\s*-\s*\1(\d+)$", text)
    if not m:
        return None
    return m.group(1), int(m.group(2)), int(m.group(3))

def ausgeschlossen(regeln, ebene, name):
    for r in regeln:
        e, o = r.get("Ebene", ""), r.get("Objekt", "")
        if e and e != ebene:
            continue
        if o == name:
            return True
        b = namens_bereich(o)
        if b:
            m = re.match(r"^(.*?)(\d+)$", name)
            if m and m.group(1) == b[0] and b[1] <= int(m.group(2)) <= b[2]:
                return True
    return False
