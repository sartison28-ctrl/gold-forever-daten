"""#160 Regel „sniper“ (Sniper-Sicherheit: Marge 10 %, Fels 110 %; Befund #164: Treffer erst ab ~18–20 % unter Markt).
Je Item/Stunde (Leitern, vt ≥ 20/Tag): Sniper-Kauf wie im Addon – alle Stufen bis zur Kaufgrenze G = w·0,95/(1+Marge)
(w = schlechtester Tag der Woche „vpmin“, sicherer Verkaufspreis), höchstens 10 % vom Tagesabsatz; Wiederverkauf zu
min(w, nächste fremde Stufe − 1c). Verkauft = „an der Reihe“ binnen 48 Std., sonst Restwert = billigstes nach 48 Std. × 0,95.
Je Item höchstens ein Kauf in 6 Std. (dasselbe Angebot nicht doppelt). Walk-Forward: Marge auf den ersten Tagen gewählt, später geprüft.
Gegenprobe (wenn SV/zustand angegeben): echte Sniper-Käufe aus dem Bilanz-Buch.  Aufruf: python3 labor/sniper_marge.py [<SV | zustand>]"""
import os, sys, statistics as st
from collections import defaultdict
import leiter_lib as L

S, K = L.leitern()
MARGEN = (5, 10, 15, 20, 30)
R = {m: defaultdict(lambda: [0, 0.0, 0.0, 0, 0]) for m in MARGEN}   # marge -> tag -> [käufe, einsatz, gewinn, verlust-fälle, verkauft]
for item, s in S.items():
    k = K.get(item, {}); w, vt = k.get("vpmin") or 0, k.get("vt") or 0
    if w <= 0 or vt < 20:
        continue
    for m in MARGEN:
        G = w * 0.95 / (1 + m / 100); letzt = -99
        for i, (t, lv, *_) in enumerate(s):
            if not lv or lv[0][0] > G or t - letzt < 6 or not L.hat_zukunft(s, i, 48):
                continue
            deckel = max(1, int(vt * 0.10)); n = kosten = 0; naechster = None
            for p, q in lv:
                if p > G or n >= deckel:
                    naechster = p; break
                q2 = min(q, deckel - n); n += q2; kosten += q2 * p
                if q2 < q:
                    naechster = p; break
            if n == 0 or not naechster or naechster > w * 1.5:
                continue
            neu = min(w, naechster - 1)
            erw = n * neu * L.GEBUEHR - kosten          # wie GF.sniperBewerten: Gewinn ≥ Marge % vom Einsatz und ≥ 5s
            if erw < kosten * m / 100 or erw < 500:
                continue
            letzt = t
            h = L.verkauft_nach(s, i, neu, 48)
            erl = n * neu * L.GEBUEHR if h is not None else n * (L.billigstes_bei(s, i, 48) or neu) * L.GEBUEHR
            g = erl - kosten
            x = R[m][L.tag(t)]; x[0] += 1; x[1] += kosten; x[2] += g; x[3] += int(g < 0); x[4] += int(h is not None)
print(f"{'Marge':>6} {'Käufe':>6} {'Einsatz':>9} {'Gewinn':>9} {'Rendite':>8} {'Verlust':>8} {'verkauft':>9}")
for m in MARGEN:
    T = R[m]; n = sum(v[0] for v in T.values()); e = sum(v[1] for v in T.values()); g = sum(v[2] for v in T.values())
    if not n:
        continue
    print(f"{m:5d}% {n:6d} {e/1e4:8.1f}g {g/1e4:+8.1f}g {g/max(1,e)*100:+7.1f}% {sum(v[3] for v in T.values())/n*100:7.0f}% {sum(v[4] for v in T.values())/n*100:8.0f}%")
tage = {d for m in MARGEN for d in R[m]}
lern, pruef = L.lern_pruef(tage)
best = max(MARGEN, key=lambda m: sum(v[2] for d, v in R[m].items() if d in lern))
gp = lambda m: sum(v[2] for d, v in R[m].items() if d in pruef)
print(f"Walk-Forward (Lernen {min(lern)}–{max(lern)}, Prüfen {min(pruef)}–{max(pruef)}): beste Marge im Lernteil {best} % → Prüfteil {gp(best)/1e4:+.1f}g, "
      f"heutige 10 % {gp(10)/1e4:+.1f}g")
if len(sys.argv) > 1:   # Gegenprobe: echte Sniper-Käufe
    sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as E
    sv = E.zustand_sv(sys.argv[1]) if os.path.isdir(sys.argv[1]) else E.sv_lesen(sys.argv[1])
    buch = sv.get("buch") or sv.get("bilanz", {}).get("buch") or []
    ks = [x for x in buch if (x.get("art") == "kauf") and (x.get("r") == "sniper")]
    vs = defaultdict(lambda: [0, 0]); ek = defaultdict(lambda: [0, 0])
    for x in buch:
        if x.get("art") == "kauf" and x.get("r") == "sniper":
            ek[x["id"]][0] += x.get("n") or 0; ek[x["id"]][1] += -(x.get("betrag") or 0)
        if x.get("art") == "verk":
            vs[x["id"]][0] += x.get("n") or 0; vs[x["id"]][1] += x.get("betrag") or 0
    gew = sum(min(vs[i][0], e[0]) * (vs[i][1] / vs[i][0] - e[1] / e[0]) for i, e in ek.items() if e[0] and vs[i][0])
    stk = sum(min(vs[i][0], e[0]) for i, e in ek.items() if e[0])
    print(f"Gegenprobe echte Sniper-Käufe: {len(ks)} Käufe, {stk} Stück wieder verkauft, Gewinn darauf {gew/1e4:+.1f}g")
print("Schwächen: „an der Reihe“ optimistisch; im Spiel ist ein Teil der Treffer „zu spät“ (Konkurrenz) – das Labor kauft jeden; nur 6 Tage Leitern")
