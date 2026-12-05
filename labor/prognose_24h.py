"""#138 (Alex 05.12. 19:44): Prognose-Ware – wie heute halten (Ziel oder 24 Std. -> Markt) gegen „sofort 24 Std. zum Fensterpreis“
und gegen „länger halten (72 Std.)“. Je Prognose-Vorschlag aus Alex' SV (abgeschlossene 72-Std.-Fenster), Einkauf wie ergebnis.py.
Verkauft = Stunde mit echten Verkäufen (verkauf_preis_median >= Angebotspreis). Gebühr 5 %. Ergebnis je Fall in % vom EK.
Aufruf: python3 labor/prognose_24h.py <GoldForever.lua> [--stunden 240]"""
import argparse, datetime as dt, os, statistics as st, sys
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as E
B = ZoneInfo("Europe/Berlin")

def ek_von(v, reihe):
    t0 = dt.datetime.fromtimestamp(v["t"], dt.timezone.utc)
    ek = v.get("m")
    if not ek:
        nah = [x for x in reihe if abs((x[0] - t0).total_seconds()) <= 2 * 3600 and x[1]]
        ek = min(nah, key=lambda x: abs((x[0] - t0).total_seconds()))[1] if nah else v.get("p")
    return t0, ek

def fensterpreis(reihe, t):
    """Median der Verkaufspreise je Ortszeit-Stunde (7 Tage vor t), bestes 3-Std.-Fenster der nächsten 24 Std."""
    std = [[] for _ in range(24)]
    for x in reihe:
        if t - dt.timedelta(days=7) <= x[0] < t and x[2] > 0 and x[3]:
            std[x[0].astimezone(B).hour].append(x[3])
    med = [st.median(s) if len(s) >= 3 else None for s in std]
    if sum(1 for m in med if m) < 12:
        return None
    h0 = t.astimezone(B).hour; best = None
    for s in range(24):
        w = [med[(h0 + s + d) % 24] for d in range(3)]; w = [x for x in w if x]
        if len(w) >= 2 and (best is None or sum(w) / len(w) > best): best = sum(w) / len(w)
    return best

def heute(reihe, t0, ek, ziel, frist_h):
    """halten: Ziel (Verkäufe >= Ziel) vorher -> zum Ziel; sonst bei frist_h zum p25"""
    last = None
    for t, p25, vn, vpm in reihe:
        h = (t - t0).total_seconds() / 3600
        if h <= 0: continue
        if vn > 0 and vpm and vpm >= ziel: return ziel * 0.95 - ek, True, h
        if p25: last = p25
        if h >= frist_h: break
    return (last or ek) * 0.95 - ek, False, frist_h

def neu24(reihe, t0, ek):
    """sofort 24 Std. zum Fensterpreis (nie unter Markt − 1c / EK ÷ 0,95 + 3 %), nach 24 Std. einmal neu, nach 48 Std. Rest zum Markt"""
    for runde in (0, 1):
        ts = t0 + dt.timedelta(hours=24 * runde)
        fp = fensterpreis(reihe, ts)
        if fp is None: return None
        markt = next((x[1] for x in reihe if abs((x[0] - ts).total_seconds()) <= 3600 and x[1]), None)
        preis = max(fp, (markt - 1) if markt else 0, ek / 0.95 * 1.03)
        for t, p25, vn, vpm in reihe:
            h = (t - ts).total_seconds() / 3600
            if 0 < h <= 24 and vn > 0 and vpm and vpm >= preis: return preis * 0.95 - ek, True, h + 24 * runde
    last = next((x[1] for x in reversed(reihe) if x[0] <= t0 + dt.timedelta(hours=48) and x[1]), ek)
    return last * 0.95 - ek, False, 48

ap = argparse.ArgumentParser(); ap.add_argument("sv"); ap.add_argument("--daten", default="daten/113"); ap.add_argument("--stunden", type=int, default=240)
a = ap.parse_args()
S = E.sv_lesen(a.sv)
jetzt = dt.datetime.now(dt.timezone.utc); ab = jetzt - dt.timedelta(hours=a.stunden)
vor, letzt = [], {}
for x in sorted((x for x in S["aktionen"] if x["a"] == "vorschl" and x.get("r") == "prognose" and x.get("id")), key=lambda x: x["t"]):
    t = dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)
    if t < ab or (jetzt - t).total_seconds() < 72 * 3600: continue
    if x["id"] in letzt and x["t"] - letzt[x["id"]] < 86400: continue
    letzt[x["id"]] = x["t"]; vor.append(x)
R = E.stunden_laden(a.daten, ab - dt.timedelta(days=8), {x["id"] for x in vor})
erg = {"heute (Ziel, sonst 24 Std. Markt)": [], "halten bis 72 Std. (Ziel, sonst Markt)": [], "NEU sofort 24 Std. Fensterpreis": []}
for v in vor:
    reihe = R.get(v["id"], [])
    t0, ek = ek_von(v, reihe)
    if not ek: continue
    ziel = v.get("z") or ek * 1.10
    n = neu24(reihe, t0, ek)
    if n is None: continue
    erg["heute (Ziel, sonst 24 Std. Markt)"].append(heute(reihe, t0, ek, ziel, 24) + (ek,))
    erg["halten bis 72 Std. (Ziel, sonst Markt)"].append(heute(reihe, t0, ek, ziel, 72) + (ek,))
    erg["NEU sofort 24 Std. Fensterpreis"].append(n + (ek,))
print(f"Prognose-Vorschläge mit Fensterpreis: {len(erg['NEU sofort 24 Std. Fensterpreis'])} ({a.stunden} Std., abgeschlossen)")
print(f"{'Strategie':40s} {'Ø je Fall':>10s} {'Median':>8s} {'Summe/EK':>9s} {'verkauft':>9s} {'Ø Std.':>7s}")
for k, L in erg.items():
    pc = [max(-1, min(1, g / e)) for g, _, _, e in L]
    print(f"{k:40s} {sum(pc)/len(pc)*100:+9.1f} % {st.median(pc)*100:+7.1f} % {sum(g for g,_,_,_ in L)/sum(e for *_,e in L)*100:+8.1f} % {sum(1 for _,ok,_,_ in L if ok)/len(L)*100:7.0f} % {st.mean(h for _,_,h,_ in L):6.1f}")
