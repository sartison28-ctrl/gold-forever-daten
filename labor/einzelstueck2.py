"""#157 Regel 16 sauber: Einzelstück-Regel durch das „Hirn“ (Alex 06.12. 22:06 „einfach so festgelegt oder geprüft?“).
Strenger als einzelstueck.py: (1) eigenes Stück gilt erst als verkauft, wenn in einer Stunde Verkäufe waren UND der BILLIGSTE
Verkaufspreis dieser Stunde >= unser Preis (dann war unser billigeres Stück sicher dabei); (2) nach Frist Notverkauf zu 90 % des dann
billigsten Angebots; (3) Gitter Rabatt × Ziel × Frist; (4) Walk-Forward: Werte nur auf der ersten Hälfte der Tage wählen, auf der
zweiten prüfen; (5) Risiko: schlechteste 10 % der Käufe."""
import csv, glob, json, os, statistics as st, itertools
from datetime import datetime
D = os.path.join(os.path.dirname(__file__), "..", "daten", "113")
K = json.load(open(os.path.join(D, "kennzahlen.json")))["items"]
S = json.load(open(os.path.join(D, "basis", "stamm.json"))); S = S.get("items", S)
KL = {"Rezept", "Verbrauchbar", "Verschiedenes", "Handwerkswaren"}   # keine Ausrüstung (Varianten/ilvl = Schein-Rabatt), keine unbekannten
ids = {int(k) for k, v in K.items() if (v.get("vp") or 0) >= 10000 and 2 <= (v.get("vt") or 0) < 100
       and (S.get(k) or {}).get("k") in KL and ((S.get(k) or {}).get("slot") or "NON_EQUIP") == "NON_EQUIP"}
R = {}
for f in sorted(glob.glob(os.path.join(D, "2026-1[12]-*.csv"))):
    for z in csv.DictReader(open(f)):
        i = int(z["item_id"])
        if i in ids and z["min"]:
            vmin = z.get("verkauf_preis_min") or ""
            R.setdefault(i, []).append((datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ").timestamp() / 3600, int(z["min"]),
                                        float(z.get("verkauf_schaetzung") or 0), float(vmin) if vmin else 0.0))
alle_t = sorted({t for r in R.values() for t, *_ in r}); mitte = alle_t[len(alle_t) // 2]
def sim(rab, zf, frist, von, bis):
    E = []
    for i, r in R.items():
        vp = K[str(i)]["vp"]; letzt = -99
        for k, (t, m, vn, vmn) in enumerate(r):
            if not (von <= t < bis) or t - letzt < 24 or m > vp * rab or r[-1][0] - t < frist: continue
            letzt = t; ziel = vp * zf; erl = None
            for t2, m2, vn2, vmn2 in r[k + 1:]:
                if t2 - t > frist: erl = m2 * 0.9 * 0.95; break
                if vn2 > 0 and vmn2 >= ziel: erl = ziel * 0.95; break
            if erl is not None: E.append(erl / m - 1)
    return E
def kurz(E):
    if len(E) < 20: return None
    s = sorted(E); return {"n": len(E), "ok": sum(1 for x in E if x > 0) / len(E), "mittel": st.mean(E), "median": st.median(E), "p10": s[len(s) // 10]}
G = list(itertools.product((0.5, 0.6, 0.7), (0.8, 0.9, 1.0), (48, 72, 120)))
lern = {g: kurz(sim(*g, 0, mitte)) for g in G}
best = max((g for g in G if lern[g]), key=lambda g: lern[g]["mittel"] * lern[g]["ok"])
print(f"Items: {len(R)} · Lernen bis {datetime.fromtimestamp(mitte*3600):%d.%m. %H Uhr}, Prüfen danach")
print("Top 5 im Lernteil (Rabatt, Ziel, Frist): Käufe · mit Gewinn · Ø · Median · schlechteste 10 %")
for g in sorted((g for g in G if lern[g]), key=lambda g: -lern[g]["mittel"] * lern[g]["ok"])[:5]:
    x = lern[g]; print(f"  {g[0]:.0%} / {g[1]:.0%} / {g[2]} Std.: {x['n']} · {x['ok']:.0%} · {x['mittel']*100:+.0f} % · {x['median']*100:+.0f} % · {x['p10']*100:+.0f} %")
for name, g in (("gewählt (Lernteil-Bester)", best), ("Vorschlag von vorhin", (0.6, 0.9, 72))):
    x = kurz(sim(*g, mitte, 1e12))
    print(f"PRÜFTEIL {name} {g[0]:.0%}/{g[1]:.0%}/{g[2]} Std.: " + (f"{x['n']} Käufe · {x['ok']:.0%} mit Gewinn · Ø {x['mittel']*100:+.0f} % · Median {x['median']*100:+.0f} % · schlechteste 10 % {x['p10']*100:+.0f} %" if x else "zu wenige Fälle"))
