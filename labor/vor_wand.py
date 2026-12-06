"""#147 (Alex 06.12. 20:08–20:11, Feueröl): GF stellte zum billigsten Angebot − 1c ein (62c); darüber nur 20 Stück bei 70c, dann
die Wand ab 81c. Alex stellte für 79c ein – sofort Käufer. Frage: Wann lohnt „vor die Wand“ (W − 1c) statt „billigstes − 1c“?
Je Stunde/Item mit Wand (Leiter-Dateien): A = billigstes − 1c, B = W − 1c. „an der Reihe“ = billigstes Angebot später > eigener Preis.
Erlös in 24/48 Std. in % von A (nicht an der Reihe = 0). Gruppen nach „Ware unter der Wand“ in Stunden Absatz (unter / vt × 24)."""
import csv, glob, json, os, statistics as st
from datetime import datetime
D = os.path.join(os.path.dirname(__file__), "..", "daten", "113")
vt = {int(k): v.get("vt") or 0 for k, v in json.load(open(os.path.join(D, "kennzahlen.json"))).get("items", {}).items()}
serie = {}
for f in sorted(glob.glob(os.path.join(D, "leiter", "*.csv"))):
    for r in csv.DictReader(open(f)):
        if not r["stufen"]: continue
        t = datetime.strptime(r["zeit_utc"], "%Y-%m-%dT%H:%MZ").timestamp() / 3600
        lv = [tuple(map(int, x.split(":"))) for x in r["stufen"].split()]
        serie.setdefault(int(r["item_id"]), []).append((t, lv, r["wand_preis"], r["unter_wand"]))
def bis(s, i, preis, max_h):
    for t, lv, *_ in s[i + 1:]:
        if t - s[i][0] > max_h: return None
        if lv and lv[0][0] > preis: return t - s[i][0]
    return None
G = {}
for item, s in serie.items():
    v = vt.get(item, 0)
    if v < 20: continue
    for i, (t, lv, wp, uw) in enumerate(s):
        if not wp or s[-1][0] - t < 48 or not lv: continue
        wp, uw = int(wp), int(uw); a = lv[0][0] - 1; b = wp - 1
        if b <= a * 1.05 or a <= 0: continue        # Wand kaum über dem billigsten: kein Unterschied
        h_unter = uw / v * 24
        g = "≤2 Std." if h_unter <= 2 else "2–6 Std." if h_unter <= 6 else "6–24 Std." if h_unter <= 24 else ">24 Std."
        x = G.setdefault(g, {"n": 0, "A24": 0, "B24": 0, "A48": 0, "B48": 0, "auf": []})
        x["n"] += 1; x["auf"].append(b / a - 1)
        for k, p in (("A", a), ("B", b)):
            h = bis(s, i, p, 48)
            if h is not None:
                x[k + "48"] += p / a
                if h <= 24: x[k + "24"] += p / a
print(f"{'Ware unter Wand':16s} {'Fälle':>6} {'Aufschlag B':>11} {'A 24h':>7} {'B 24h':>7} {'A 48h':>7} {'B 48h':>7}")
for g in ("≤2 Std.", "2–6 Std.", "6–24 Std.", ">24 Std."):
    x = G.get(g)
    if not x: continue
    n = x["n"]
    print(f"{g:16s} {n:6d} {st.median(x['auf'])*100:+9.0f} % {x['A24']/n*100:6.0f}% {x['B24']/n*100:6.0f}% {x['A48']/n*100:6.0f}% {x['B48']/n*100:6.0f}%")
