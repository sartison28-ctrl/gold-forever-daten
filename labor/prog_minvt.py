"""#92 (Alex 04.12. 18:15 „ja“ zu Wächter-V1): Prognose-Karten erst ab 100 verkauften Stück/Tag (GF.PROG.minVt 20 -> 100)?
Grundlage: Ergebnis-Check (labor/ergebnis.py --json) aller Prognose-Vorschläge; Absatz je Item = Ø verkauf_schaetzung/Tag der
7 Tage vor dem Vorschlag (gleiche Einheit wie x.vt im Addon: Stück/Tag). Aufruf: python3 labor/prog_minvt.py /tmp/erg.json"""
import sys, json, csv, glob, datetime as dt, collections
E = json.load(open(sys.argv[1]))
V = [v for v in E["vorschlaege"] if v.get("r") == "prognose" and v.get("stand") in ("ziel", "fiel")]
ids = {int(v["id"]) for v in V}
S = collections.defaultdict(list)
for f in sorted(glob.glob("daten/113/2026-*.csv")):
    for r in csv.DictReader(open(f)):
        i = int(r["item_id"])
        if i in ids and r["verkauf_schaetzung"]:
            S[i].append((dt.datetime.strptime(r["zeit_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc).timestamp(), float(r["verkauf_schaetzung"])))
for v in V:
    t = v["t"]; w = [s for (u, s) in S[int(v["id"])] if t - 7 * 86400 <= u < t]
    v["absatz"] = sum(w) / 7 if w else 0
def zeile(nm, g):
    if g: print(f"{nm:20s} {len(g):4d} Vorschläge · Ziel erreicht {sum(v['stand'] == 'ziel' for v in g) / len(g) * 100:3.0f} %")
print(f"Prognose-Vorschläge mit Ausgang (7 Tage): {len(V)}")
for nm, a, b in (("< 20/Tag", 0, 20), ("20–100", 20, 100), ("100–300", 100, 300), (">= 300", 300, 1e12)):
    zeile(nm, [v for v in V if a <= v["absatz"] < b])
alt = [v for v in V if v["absatz"] >= 20]; neu = [v for v in V if v["absatz"] >= 100]
for nm, g in (("ALT (ab 20)", alt), ("NEU (ab 100)", neu)):
    zeile(nm, g)
print(f"wegfallend: {len(alt) - len(neu)} von {len(alt)} Vorschlägen ({(len(alt) - len(neu)) / max(1, len(alt)) * 100:.0f} %)")
