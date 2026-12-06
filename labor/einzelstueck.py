"""#157 (Alex 06.12. 22:00: „Risiko-Items 1–2 Stück, hoher Einsatz, hoher Gewinn – werden gar nicht geprüft“): Teure Items mit
wenig Absatz (VK >= 1g, 2–100 Verkäufe/Tag) fallen durch Prognose (>= 100/Tag) und Flip (>= 25 Stück). Labor: billigstes Angebot
<= R × VK (Kauf 1 Stück zum Mindestpreis), Verkauf, sobald in 72 Std. eine Stunde Verkäufe mit Median >= Z × VK hat (dann zu Z × VK),
sonst nach 72 Std. zum dann billigsten − 1c. Je Item höchstens 1 Kauf je 24 Std. Ergebnis nach 5 % Gebühr."""
import csv, glob, json, os, statistics as st
from datetime import datetime
D = os.path.join(os.path.dirname(__file__), "..", "daten", "113")
K = json.load(open(os.path.join(D, "kennzahlen.json")))["items"]
ids = {int(k) for k, v in K.items() if (v.get("vp") or 0) >= 10000 and 2 <= (v.get("vt") or 0) < 100}
R = {}
for f in sorted(glob.glob(os.path.join(D, "2026-1[12]-*.csv"))):
    for z in csv.DictReader(open(f)):
        i = int(z["item_id"])
        if i in ids and z["min"]:
            R.setdefault(i, []).append((datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ").timestamp() / 3600, int(z["min"]), float(z.get("verkauf_schaetzung") or 0), float(z.get("verkauf_preis_median") or 0)))
print(f"Items VK >= 1g, 2–100 Verkäufe/Tag: {len(ids)}, mit Stundendaten: {len(R)}")
for rab, zf in ((0.6, 0.9), (0.7, 0.9), (0.7, 1.0), (0.8, 1.0)):
    E = []; ein = gew = 0
    for i, r in R.items():
        vp = K[str(i)]["vp"]; letzt = -99
        for k, (t, m, vn, vpm) in enumerate(r):
            if t - letzt < 24 or m > vp * rab or r[-1][0] - t < 72: continue
            letzt = t; erl = None
            for t2, m2, vn2, vpm2 in r[k + 1:]:
                if t2 - t > 72: erl = (m2 - 1) * 0.95; break
                if vn2 > 0 and vpm2 >= vp * zf: erl = vp * zf * 0.95; break
            if erl is None: continue
            E.append(erl / m - 1); ein += m; gew += erl - m
    if E:
        print(f"  Kauf <= {rab:.0%} VK, Ziel {zf:.0%} VK: {len(E)} Käufe · Ziel/Gewinn {sum(1 for x in E if x > 0)/len(E)*100:.0f} % · Ø je Kauf {st.mean(E)*100:+.1f} % · Median {st.median(E)*100:+.1f} % · Summe {gew/ein*100:+.1f} % auf {ein/10000:.0f}g Einsatz")
