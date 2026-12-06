"""#160 Regel „wand_unter_ziel“ (Alex 06.12. 22:21: „lieber ein paar % Gewinn opfern, wenn es die Chance erhöht, überhaupt zu verkaufen“).
Heute stellt GF zum Ziel ein, ohne eine große Wand KNAPP darunter zu prüfen. Frage: Lohnt es, bei einer Wand unter dem Ziel
für Wand − 1c einzustellen?  Je Item/Stunde (Leiter-Dateien, vt ≥ 20/Tag, 48 Std. Zukunft), Ziel Z = 7-Tage-VK × f (f = 1,05 /
1,10 / 1,20, wie Tageshoch/Rhythmus/Prognose-Ziele). Wand = größte Stufe im Bereich [0,85·Z, Z) mit ≥ 2 Std. Absatz.
A = zum Ziel, B = Wand − 1c. Verkauft = „an der Reihe“ (billigstes später > eigener Preis). Erlös nach Gebühr in % von A·0,95,
nicht verkauft = 0 (gebundenes Gold). Walk-Forward: Gewinner je Abstands-Gruppe auf den ersten Tagen gewählt, auf den späteren geprüft."""
import statistics as st
from collections import defaultdict
import leiter_lib as L

S, K = L.leitern()
G = defaultdict(lambda: {"n": 0, "A24": 0.0, "B24": 0.0, "A48": 0.0, "B48": 0.0, "hA": [], "hB": []})
WF = defaultdict(lambda: defaultdict(lambda: [0, 0.0, 0.0]))   # gruppe -> tag -> [n, A48, B48]
for item, s in S.items():
    k = K.get(item, {}); vp, vt = k.get("vp") or 0, k.get("vt") or 0
    if vp <= 0 or vt < 20:
        continue
    for i, (t, lv, *_) in enumerate(s):
        if not lv or not L.hat_zukunft(s, i, 48):
            continue
        for f in (1.05, 1.10, 1.20):
            Z = int(vp * f)
            if lv[0][0] >= Z:
                continue
            kand = [(p, q) for p, q in lv if Z * 0.85 <= p < Z and q >= vt * 2 / 24]
            if not kand:
                continue
            wp = max(kand, key=lambda x: x[1])[0]
            b = wp - 1
            if b <= lv[0][0]:
                continue
            abst = Z / wp - 1
            g = f"Ziel {f:.2f}× · Wand {'<5' if abst < .05 else '5–10' if abst < .10 else '≥10'} % drunter"
            x = G[g]; x["n"] += 1
            for key, p in (("A", Z), ("B", b)):
                h = L.verkauft_nach(s, i, p, 48)
                if h is not None:
                    x[key + "48"] += p / Z; x["h" + key].append(h)
                    if h <= 24:
                        x[key + "24"] += p / Z
            w = WF[g][L.tag(t)]; w[0] += 1
            hA, hB = L.verkauft_nach(s, i, Z, 48), L.verkauft_nach(s, i, b, 48)
            w[1] += (Z / Z if hA is not None else 0); w[2] += (b / Z if hB is not None else 0)
print(f"{'Gruppe':34s} {'Fälle':>6} {'A 24h':>6} {'B 24h':>6} {'A 48h':>6} {'B 48h':>6} {'Ø Std. A':>8} {'Ø Std. B':>8}")
for g in sorted(G):
    x = G[g]; n = x["n"]
    if n < 20:
        continue
    print(f"{g:34s} {n:6d} {x['A24']/n*100:5.0f}% {x['B24']/n*100:5.0f}% {x['A48']/n*100:5.0f}% {x['B48']/n*100:5.0f}% "
          f"{(st.mean(x['hA']) if x['hA'] else 0):8.1f} {(st.mean(x['hB']) if x['hB'] else 0):8.1f}")
# Walk-Forward
alle_tage = {d for g in WF for d in WF[g]}
lern, pruef = L.lern_pruef(alle_tage)
gew, n_p = 0.0, 0
wahl = {}
for g, tage in WF.items():
    a = sum(v[1] for d, v in tage.items() if d in lern); b = sum(v[2] for d, v in tage.items() if d in lern)
    if sum(v[0] for d, v in tage.items() if d in lern) < 20:
        continue
    wahl[g] = "B" if b > a else "A"
    pa = sum(v[1] for d, v in tage.items() if d in pruef); pb = sum(v[2] for d, v in tage.items() if d in pruef)
    np_ = sum(v[0] for d, v in tage.items() if d in pruef)
    if np_:
        gew += ((pb if wahl[g] == "B" else pa) - pa); n_p += np_
nB = sum(1 for v in wahl.values() if v == "B")
print(f"Walk-Forward: Lernen {min(lern) if lern else '-'}–{max(lern) if lern else '-'}, Prüfen {min(pruef) if pruef else '-'}–{max(pruef) if pruef else '-'}: "
      f"B (vor die Wand) in {nB} von {len(wahl)} Gruppen gewählt, im Prüfteil {gew/max(1,n_p)*100:+.1f} Prozentpunkte je Fall gegen „immer zum Ziel“ ({n_p} Fälle)")
tot = {k: sum(G[g][k] for g in G) for k in ("A48", "B48")}; ntot = sum(G[g]["n"] for g in G)
print(f"Gesamt {ntot} Fälle: Erlös 48 Std. zum Ziel {tot['A48']/max(1,ntot)*100:.0f} %, vor der Wand {tot['B48']/max(1,ntot)*100:.0f} % (in % vom Ziel-Erlös)")
print("Schwächen: „an der Reihe“ ist optimistisch (Käufer nicht garantiert); nur 6 Tage Leitern; Ziel hier = 7-Tage-VK × f, nicht das echte GF-Ziel je Kauf")
