"""#127 Labor Wand (Alex 05.12.): Wie lange dauert es, bis ein Angebot unter / an / über der Wand an der Reihe ist?
Grundlage: stündliche Preisleitern daten/113/leiter/*.csv (10 günstigste Stufen, Wand = größte Stufe >= max(20, 3x Median), nicht die erste).
„an der Reihe“ = der günstigste Preis im AH liegt zu einer späteren Stunde ÜBER dem eigenen Preis (alles Billigere ist weg).
Vorhersage = Stück vor dir / Tagesabsatz (vt aus kennzahlen.json).  Aufruf: python3 labor/wand.py [haus]"""
import csv, glob, json, os, sys, statistics as st
from datetime import datetime
haus = sys.argv[1] if len(sys.argv) > 1 else "113"
D = os.path.join(os.path.dirname(__file__), "..", "daten", haus)
vt = {int(k): v.get("vt") or 0 for k, v in json.load(open(os.path.join(D, "kennzahlen.json"))).get("items", {}).items()}
serie = {}
for f in sorted(glob.glob(os.path.join(D, "leiter", "*.csv"))):
    for r in csv.DictReader(open(f)):
        if not r["stufen"]:
            continue
        t = datetime.strptime(r["zeit_utc"], "%Y-%m-%dT%H:%MZ").timestamp() / 3600
        lv = [tuple(map(int, x.split(":"))) for x in r["stufen"].split()]
        serie.setdefault(int(r["item_id"]), []).append((t, lv, r["wand_preis"], r["wand_menge"], r["unter_wand"]))
def stunden_bis(s, i, preis, max_h=48):
    t0 = s[i][0]
    for t, lv, *_ in s[i + 1:]:
        if t - t0 > max_h:
            return None
        if lv and lv[0][0] > preis:
            return t - t0
    return None
fall = {"unter": [], "ueber": []}
n_w = 0
for item, s in serie.items():
    v = vt.get(item, 0)
    if v < 20:
        continue
    for i, (t, lv, wp, wm, uw) in enumerate(s):
        if not wp or s[-1][0] - t < 48:
            continue
        n_w += 1
        wp, wm, uw = int(wp), int(wm), int(uw)
        for art, preis, vor in (("unter", wp - 1, uw), ("ueber", wp + 1, uw + wm)):
            h = stunden_bis(s, i, preis)
            fall[art].append((vor / v * 24, h, preis))
print(f"Haus {haus}: {len(serie)} Items mit Leiter, {n_w} Stunden-Wände (vt >= 20, mit 48 Std. Nachlauf)")
for art, x in fall.items():
    in24 = sum(1 for _, h, _ in x if h is not None and h <= 24) / len(x)
    in48 = sum(1 for _, h, _ in x if h is not None) / len(x)
    hs = [h for _, h, _ in x if h is not None]
    pred = st.median(p for p, _, _ in x)
    print(f"  {art:5s} der Wand: an der Reihe in 24 Std. {in24*100:4.0f} % · in 48 Std. {in48*100:4.0f} % · Median {st.median(hs):4.1f} Std. (wenn ja) · Vorhersage Median {pred:4.1f} Std.")
# Güte der Vorhersage: Fälle nach vorhergesagter Wartezeit gruppieren
print("  Vorhersage (Stück vor dir / Tagesabsatz) gegen echt – Anteil an der Reihe in 24 Std.:")
alle = fall["unter"] + fall["ueber"]
for lo, hi in ((0, 2), (2, 6), (6, 12), (12, 24), (24, 48), (48, 1e9)):
    g = [h for p, h, _ in alle if lo <= p < hi]
    if g:
        print(f"    Vorhersage {lo:>2}–{hi if hi < 1e9 else '∞':>2} Std.: n={len(g):6d}  in 24 Std. {sum(1 for h in g if h is not None and h <= 24)/len(g)*100:4.0f} %  in 48 Std. {sum(1 for h in g if h is not None)/len(g)*100:4.0f} %")

# Teil 2: Entscheidung – knapp unter die Wand (W−1) oder höher (W × f) einstellen? Erlös in 24/48 Std. je Angebot
# (verkauft = an der Reihe; nicht verkauft = 0 in diesem Zeitraum, Ware bleibt liegen; Gebühr 5 %)
print("  Einstellpreis gegen Wand (Erlös in % vom Wand-Preis, je Angebot, inkl. 5 % Gebühr; an der Reihe in 24 Std.):")
for f in (0.999, 1.02, 1.05, 1.10, 1.20, 1.30):
    in24 = er24 = er48 = n = 0
    for item, s in serie.items():
        if vt.get(item, 0) < 20:
            continue
        for i, (t, lv, wp, wm, uw) in enumerate(s):
            if not wp or s[-1][0] - t < 48:
                continue
            wp = int(wp); preis = wp - 1 if f < 1 else int(wp * f)
            h = stunden_bis(s, i, preis)
            n += 1
            if h is not None:
                er48 += preis / wp * 0.95
                if h <= 24:
                    in24 += 1; er24 += preis / wp * 0.95
    print(f"    {'W−1c' if f < 1 else 'W×%.2f' % f:7s}: an der Reihe 24 Std. {in24/n*100:4.0f} % · Erlös 24 Std. {er24/n*100:5.1f} % · 48 Std. {er48/n*100:5.1f} %")

# Teil 3: Wand-Flip – alles unter der Wand kaufen, zu W−1c wieder einstellen. Ergebnis je Fall:
# an der Reihe in 48 Std. -> Erlös (W−1)×0,95×Menge − Kosten; sonst konservativ 0 (Ware zum Einkauf weiter gehalten) − Einstellgebühr ~1 %.
print("  Wand-Flip (alles unter der Wand kaufen, zu W−1c einstellen), je Mindest-Rendite:")
for minR in (0.10, 0.15, 0.25, 0.40):
    fl = []
    for item, s in serie.items():
        v = vt.get(item, 0)
        if v < 20:
            continue
        for i, (t, lv, wp, wm, uw) in enumerate(s):
            if not wp or s[-1][0] - t < 48:
                continue
            wp = int(wp)
            unter = [(p, m) for p, m in lv if p < wp]
            n = sum(m for _, m in unter)
            if n == 0 or n > v * 0.5:          # höchstens ein halber Tagesabsatz
                continue
            kosten = sum(p * m for p, m in unter)
            erl = (wp - 1) * 0.95 * n
            if erl < kosten * (1 + minR) or erl - kosten < 2000:   # >= Mindest-Rendite und >= 20s
                continue
            h = stunden_bis(s, i, wp - 1)
            gew = (erl - kosten) if h is not None else 0
            fl.append((gew - kosten * 0.01, h, kosten, item))
    if not fl:
        print(f"    >= {minR*100:.0f} %: keine Fälle"); continue
    items = len({x[3] for x in fl})
    ok48 = sum(1 for x in fl if x[1] is not None) / len(fl)
    print(f"    >= {minR*100:3.0f} %: {len(fl):5d} Fälle ({items} Items) · verkauft in 48 Std. {ok48*100:3.0f} % · Ø Gewinn je Fall {st.mean(x[0] for x in fl)/1e4:+.2f}g · Ø Einsatz {st.mean(x[2] for x in fl)/1e4:.2f}g · Median Gewinn {st.median(x[0] for x in fl)/1e4:+.2f}g")
