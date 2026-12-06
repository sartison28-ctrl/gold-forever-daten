"""#144 (Alex 06.12. 19:58: Feueröl „Verlust begrenzen für 49c“ – „Verlust begrenzen kommt zu schnell“): Prognose-Ausstieg.
Je Prognose-Vorschlag (SV, abgeschlossene 96-Std.-Fenster): halten bis Ziel (>= 3 Stunden Verkäufe >= Ziel), sonst nach Frist F
aussteigen – (a) zum billigsten Angebot (p25 der Stunde, wie heute „zum Marktpreis“) oder (b) zum üblichen Verkaufspreis =
Median der echten Verkaufspreise der letzten 24 Std. (nie über Ziel), 8 Std. angeboten, verkauft wenn eine Stunde Verkäufe >= Preis
hat; sonst danach zum p25. Ergebnis je Fall in % vom EK nach 5 % Gebühr.  Aufruf: python3 labor/prognose_ausstieg.py <SV>"""
import argparse, datetime as dt, os, statistics as st, sys
sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as E
import importlib.util
spec = importlib.util.spec_from_file_location("p24", os.path.join(os.path.dirname(__file__), "prognose_24h.py"))

def ek_von(v, reihe):
    t0 = dt.datetime.fromtimestamp(v["t"], dt.timezone.utc); ek = v.get("m")
    if not ek:
        nah = [x for x in reihe if abs((x[0] - t0).total_seconds()) <= 2 * 3600 and x[1]]
        ek = min(nah, key=lambda x: abs((x[0] - t0).total_seconds()))[1] if nah else v.get("p")
    return t0, ek

def lauf(reihe, t0, ek, ziel, frist, art):
    n = 0; last = None
    for idx, (t, p25, vn, vpm) in enumerate(reihe):
        h = (t - t0).total_seconds() / 3600
        if h <= 0: continue
        if vn > 0 and vpm and vpm >= ziel:
            n += 1
            if n >= 3: return ziel * 0.95 - ek, "ziel", h
        if p25: last = p25
        if h >= frist:
            if art == "p25":
                return min(last or ek, ziel) * 0.95 - ek, "frist", h
            vor = [x[3] for x in reihe if x[2] > 0 and x[3] and 0 <= (t - x[0]).total_seconds() <= 24 * 3600]
            preis = min(st.median(vor), ziel) if vor else (last or ek)
            preis = min(max(preis, last or 0), ziel)
            for t2, p2, vn2, vpm2 in reihe[idx + 1:]:
                h2 = (t2 - t).total_seconds() / 3600
                if h2 > 8: break
                if vn2 > 0 and vpm2 and vpm2 >= preis: return preis * 0.95 - ek, "üblich", h + h2
            nach = [x[1] for x in reihe if x[1] and 8 <= (x[0] - t).total_seconds() / 3600 <= 9]
            return min((nach[0] if nach else last) or ek, ziel) * 0.95 - ek, "danach p25", h + 8
    return None

ap = argparse.ArgumentParser(); ap.add_argument("sv"); ap.add_argument("--daten", default="daten/113"); ap.add_argument("--stunden", type=int, default=300); ap.add_argument("--quelle", default="prognose")
a = ap.parse_args()
S = E.sv_lesen(a.sv); jetzt = dt.datetime.now(dt.timezone.utc); ab = jetzt - dt.timedelta(hours=a.stunden)
vor, letzt = [], {}
for x in sorted((x for x in S["aktionen"] if x["a"] == "vorschl" and x.get("r") in a.quelle.split(",") and x.get("id")), key=lambda x: x["t"]):
    t = dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)
    if t < ab or (jetzt - t).total_seconds() < 90 * 3600: continue
    if x["id"] in letzt and x["t"] - letzt[x["id"]] < 86400: continue
    letzt[x["id"]] = x["t"]; vor.append(x)
R = E.stunden_laden(a.daten, ab - dt.timedelta(days=2), {x["id"] for x in vor})
print(f"Vorschläge {a.quelle} (abgeschlossen, {a.stunden} Std.): {len(vor)}")
print(f"{'Frist':>6} {'Ausstieg':12s} {'Ø je Fall':>10} {'Median':>8} {'Summe/EK':>9} {'Ziel':>6} {'Ø Std.':>7}")
for frist in (12, 24, 48, 72):
    for art in ("p25", "üblich"):
        L = []
        for v in vor:
            reihe = R.get(v["id"], []); t0, ek = ek_von(v, reihe)
            if not ek: continue
            r = lauf(reihe, t0, ek, v.get("z") or ek * 1.1, frist, art)
            if r: L.append((r[0], ek, r[1], r[2]))
        if not L: continue
        pc = [max(-1, min(1, g / e)) for g, e, _, _ in L]
        print(f"{frist:>5}h {('billigstes' if art=='p25' else 'üblicher Preis'):12s} {sum(pc)/len(pc)*100:+9.1f} % {st.median(pc)*100:+7.1f} % {sum(g for g,*_ in L)/sum(e for _,e,*_ in L)*100:+8.1f} % {sum(1 for x in L if x[2]=='ziel')/len(L)*100:5.0f} % {st.mean(x[3] for x in L):6.1f}")
