"""#155 (Alex 06.12. 21:52, Kriecherfleisch: 1 Stk. 2s 98c, dann 17 zu 3s 39c, 165 zu 3s 49c – „einer, der schnell weg will, nicht
der Markt“): Ist ein einzelnes Billigangebot ein Marktsignal? Preisleitern (stündlich): billigste Stufe ≤ 5 Stück und ≥ 8 % unter dem
Preis, ab dem ≥ 20 Stück liegen (= „Markt“). Gemessen: (a) Einzelangebot nach 1/3 Std. weg (billigstes später > sein Preis),
(b) Markt (≥ 20 Stück) fällt binnen 8 Std. auf ≤ Einzelpreis + 2 %, (c) Markt 8 Std. später gegen Markt jetzt."""
import csv, glob, os, statistics as st
from datetime import datetime
D = os.path.join(os.path.dirname(__file__), "..", "daten", "113")
S = {}
for f in sorted(glob.glob(os.path.join(D, "leiter", "*.csv"))):
    for r in csv.DictReader(open(f)):
        if not r["stufen"]: continue
        t = datetime.strptime(r["zeit_utc"], "%Y-%m-%dT%H:%MZ").timestamp() / 3600
        S.setdefault(int(r["item_id"]), []).append((t, [tuple(map(int, x.split(":"))) for x in r["stufen"].split()]))
def markt(lv, k=20):
    n = 0
    for p, q in lv:
        n += q
        if n >= k: return p
    return None
F = []
for iid, s in S.items():
    for i, (t, lv) in enumerate(s):
        if len(lv) < 2 or lv[0][1] > 5: continue
        m = markt(lv)
        if not m or lv[0][0] > m * 0.92: continue
        e = lv[0][0]; weg1 = weg3 = False; fiel = False; m8 = None
        for t2, lv2 in s[i + 1:]:
            h = t2 - t
            if h > 8.5: break
            if lv2 and lv2[0][0] > e:
                if h <= 1.5: weg1 = True
                if h <= 3.5: weg3 = True
            m2 = markt(lv2)
            if m2 and m2 <= e * 1.02: fiel = True
            if m2 and 7.5 <= h <= 8.5: m8 = m2 / m
        F.append((weg1, weg3, fiel, m8))
n = len(F)
print(f"Einzel-Unterbieter (≤ 5 Stk., ≥ 8 % unter dem Markt ab 20 Stk.): {n} Fälle")
print(f"  (a) nach 1 Std. weg: {sum(x[0] for x in F)/n*100:.0f} % · nach 3 Std. weg: {sum(x[1] for x in F)/n*100:.0f} %")
print(f"  (b) Markt fiel binnen 8 Std. auf den Einzelpreis: {sum(x[2] for x in F)/n*100:.0f} %")
m8 = [x[3] for x in F if x[3]]
print(f"  (c) Markt nach 8 Std. gegen jetzt: Median {(st.median(m8)-1)*100:+.1f} % (n={len(m8)})")
# Vergleich: alle anderen Stunden (kein Einzel-Unterbieter) – Markt nach 8 Std. gegen jetzt
B = []
for iid, s in S.items():
    for i, (t, lv) in enumerate(s):
        if len(lv) < 2: continue
        m = markt(lv)
        if not m or (lv[0][1] <= 5 and lv[0][0] <= m * 0.92): continue
        for t2, lv2 in s[i + 1:]:
            h = t2 - t
            if h > 8.5: break
            if 7.5 <= h <= 8.5:
                m2 = markt(lv2)
                if m2: B.append(m2 / m)
                break
print(f"  Vergleich ohne Einzel-Unterbieter: Markt nach 8 Std. Median {(st.median(B)-1)*100:+.1f} % (n={len(B)}) · fällt ≥ 8 %: {sum(1 for x in B if x <= 0.92)/len(B)*100:.0f} % gegen {sum(1 for x in m8 if x <= 0.92)/len(m8)*100:.0f} % mit Einzel-Unterbieter")
