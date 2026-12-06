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

# Teil 2 (Feueröl-Fall: Wand nach GF.wand = 85c mit 8.536 Stk.; davor 81–84c mit ~2.900 Stk. → Teil 1 hätte NICHT angehoben).
# Regel „höchstens X Std. Absatz vor dir“: höchster Preis p_k − 1c, unter dem höchstens vt × X/24 Stück liegen; nie über 1,5 × 7-Tage-VK.
vp = {int(k): v.get("vp") or v.get("m") or 0 for k, v in json.load(open(os.path.join(D, "kennzahlen.json"))).get("items", {}).items()}
print("\nTeil 2: höchstens X Std. Absatz vor dir (Erlös in % von A = billigstes − 1c, nicht an der Reihe = 0)")
print(f"{'X':>5} {'Fälle':>6} {'angehoben':>9} {'Aufschlag':>9} {'A 24h':>6} {'B 24h':>6} {'A 48h':>6} {'B 48h':>6}")
for X, MIN in ((1, 0), (2, 0), (4, 0), (1, .10), (2, .10), (2, .20), (4, .10)):
    n = geh = A24 = B24 = A48 = B48 = 0; auf = []; LA24 = LB24 = LA48 = LB48 = 0
    for item, s in serie.items():
        v = vt.get(item, 0)
        if v < 20: continue
        for i, (t, lv, wp, uw) in enumerate(s):
            if s[-1][0] - t < 48 or not lv or len(lv) < 2: continue
            a = lv[0][0] - 1
            if a <= 0: continue
            grenze = v * X / 24; cum = 0; b = a
            for k in range(1, len(lv)):
                cum += lv[k - 1][1]
                if cum > grenze: break
                b = max(b, lv[k][0] - 1)
            if vp.get(item): b = min(b, int(vp[item] * 1.5))
            b = max(a, b)
            if b < a * (1 + MIN): b = a
            n += 1
            if b > a: geh += 1; auf.append(b / a - 1)
            for k, p in (("A", a), ("B", b)):
                h = bis(s, i, p, 48)
                if h is not None:
                    w48 = 1 if k == "A" else p / a; w24 = w48 if h <= 24 else 0
                    if k == "A": A48 += w48; A24 += w24
                    else: B48 += w48; B24 += w24
                    if b > a:
                        if k == "A": LA48 += w48; LA24 += w24
                        else: LB48 += w48; LB24 += w24
    print(f"{X:>3}h{'≥%d%%' % (MIN*100) if MIN else '':>5} {n:6d} {geh/n*100:8.0f}% {st.median(auf)*100 if auf else 0:+8.0f}% {A24/n*100:5.0f}% {B24/n*100:5.0f}% {A48/n*100:5.0f}% {B48/n*100:5.0f}%   nur angehobene: A/B 24h {LA24/max(1,geh)*100:4.0f}/{LB24/max(1,geh)*100:4.0f} %  48h {LA48/max(1,geh)*100:4.0f}/{LB48/max(1,geh)*100:4.0f} %")
