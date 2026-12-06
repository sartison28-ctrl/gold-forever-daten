"""#151 (Alex 06.12. 21:41, Lebenswurz: GitHub 21:27 billigstes 4s94c/1391 Stk., im Spiel 21:41 billigstes 14s96c – Markt-Reset;
GF wollte 6s64c = Deckel 1,5× VK): Wie lange hält ein Reset? Aus den Stunden-CSV: billigstes Angebot springt von <= 1,2× VK auf
>= 2× VK (Item mit >= 500 Verkäufen/Tag). Gemessen: wann fällt das billigste wieder unter 1,5× / 1,2× VK, und wurde in der Zeit zum
Reset-Preis verkauft (Verkaufs-Median >= 90 % des Reset-Preises)?  Aufruf: python3 labor/reset_halt.py"""
import csv, glob, json, os, statistics as st, datetime as dt
from collections import defaultdict
D = os.path.join(os.path.dirname(__file__), "..", "daten", "113")
K = json.load(open(os.path.join(D, "kennzahlen.json")))["items"]
R = defaultdict(list)
for f in sorted(glob.glob(os.path.join(D, "2026-1[12]-*.csv"))):
    for z in csv.DictReader(open(f)):
        k = K.get(z["item_id"])
        if not k or (k.get("vt") or 0) < 500 or not k.get("vp") or not z["min"]: continue
        R[int(z["item_id"])].append((dt.datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ"), int(z["min"]), float(z.get("verkauf_schaetzung") or 0), float(z.get("verkauf_preis_median") or 0)))
F = []
for iid, r in R.items():
    vp = K[str(iid)]["vp"]
    for i in range(1, len(r)):
        if r[i - 1][1] <= vp * 1.2 and r[i][1] >= vp * 2 and (r[i][0] - r[i - 1][0]).total_seconds() <= 2 * 3600:
            t0, pr = r[i][0], r[i][1]; h15 = h12 = None; vk = 0
            for t, m, vn, vpm in r[i + 1:]:
                h = (t - t0).total_seconds() / 3600
                if h > 48: break
                if vn > 0 and vpm >= pr * 0.9 and h15 is None: vk += vn
                if h15 is None and m < vp * 1.5: h15 = h
                if h12 is None and m < vp * 1.2: h12 = h; break
            F.append((h15, h12, vk, pr / vp))
print(f"Resets (Sprung auf >= 2× VK, Items >= 500/Tag): {len(F)}")
for g in (2, 4, 8, 24):
    print(f"  billigstes noch >= 1,5× VK nach {g:2d} Std.: {sum(1 for a,_,_,_ in F if a is None or a > g)/len(F)*100:4.0f} %")
print(f"  Median bis < 1,5× VK: {st.median([a for a,_,_,_ in F if a is not None]):.1f} Std. · in der Zeit Verkäufe zum Reset-Preis (Median Stück): {st.median([v for *_,v,_ in [(a,b,c,d) for a,b,c,d in F]]):.0f}")
print(f"  Sprung Median {st.median([x[3] for x in F]):.1f}× VK")

# Teil 2 (Alex 21:45: Lebenswurz für 9s 99c = 2,25× VK eingestellt, sofort weg): zu welchem Vielfachen des VK wurde während eines
# Resets (bis das billigste wieder < 1,5× VK fällt, höchstens 8 Std.) echt verkauft? Erlös je Fall bei Angebot zu f × VK:
# verkauft, wenn in der Zeit eine Stunde mit Verkäufen und Verkaufs-Median >= f × VK vorkam.
print("\nTeil 2: Angebot zu f × VK während des Resets – Anteil Fälle mit Verkauf zu >= f × VK (höchstens 8 Std.)")
for f in (1.5, 1.75, 2.0, 2.25, 2.5, 3.0):
    ok = n = 0
    for iid, r in R.items():
        vp = K[str(iid)]["vp"]
        for i in range(1, len(r)):
            if r[i - 1][1] <= vp * 1.2 and r[i][1] >= vp * 2 and (r[i][0] - r[i - 1][0]).total_seconds() <= 2 * 3600:
                n += 1; t0 = r[i][0]
                for t, m, vn, vpm in r[i:]:
                    if (t - t0).total_seconds() > 8 * 3600 or (t > t0 and m < vp * 1.5): break
                    if vn > 0 and vpm >= vp * f: ok += 1; break
    print(f"  f = {f:4.2f}: {ok/n*100:4.0f} % verkauft · Erwartung je Stück {ok/n*f:4.2f}× VK (Rest später zu ~1× VK nicht eingerechnet)")
