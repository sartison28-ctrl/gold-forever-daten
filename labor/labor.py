#!/usr/bin/env python3
# KOPIE aus gold-forever-addon/analyse/pruefstand/labor.py (dort führend) – läuft im Hintergrund in der GitHub-Action (Alex 30.11. 01:39: „Labor immer im Hintergrund → Wächter“). Bei Änderungen beide Dateien gleich halten.
"""Gold Forever – Labor (Prüfstand) für den täglichen Wächter.  LOGIK 2.88.1, 29.11.2026.

Spielt die Dip-Kauf-Regel des Addons (GF.dipPruefen) Stunde für Stunde auf den echten GitHub-Daten durch – mit DENSELBEN
Formeln wie kennzahlen.py (Preis = billigstes Angebot „min“, Woche = Median der Tagesmediane, vp = mengengewichteter
Verkaufspreis 7 Tage, Tiefs/erholt wie Erholungsquote, Flut = Stück / Median-Bestand, fall = Tage in Folge fallend).

Bewertung nur dort, wo das Ergebnis feststeht: Entscheidungen von vor 9 Tagen bis vor 48 Std.; jeder Kauf wird an den
echten Verkäufen der folgenden 48 Std. gemessen (verkauft, wenn echte Verkäufe ≥ Ziel; sonst Notverkauf nach 48 Std.).
Lernen = erste Hälfte des Fensters, Prüfen = zweite Hälfte (ungesehen).

Aufruf:  python3 labor.py <daten/113> [<GoldForever_Lernen.lua>] [--aus <ordner>]
Ausgabe: labor.md (≤ 60 Zeilen, für den Wächter) und labor.json
"""
import os, csv, glob, json, os, re, sys, datetime as dt
from collections import defaultdict
import numpy as np

# Werte und Leitplanken wie im Addon (Core.lua GF.DIP_REGEL / GF.DIP_LEIT) – Lern-Datei regel.dip überschreibt
DIP = dict(rabatt=15, tiefs=3, erh=80, flut=150, fall=3, rend=10, minGewinn=2000, minUmsatz=20, anteil=2.5, max=100, budget=75, trendRef=-10)
LEIT = dict(rabatt=(8, 30), tiefs=(1, 6), erh=(50, 95), flut=(100, 300), fall=(2, 5), rend=(5, 25), minGewinn=(500, 5000),
            minUmsatz=(10, 200), anteil=(1, 10), max=(20, 400), budget=(5, 80), trendRef=(-30, 0))
SCHRITT = dict(rabatt=3, tiefs=1, erh=5, flut=25, fall=1, rend=2, minGewinn=1000, minUmsatz=10)
NAMEN = dict(rabatt="Rabatt zum echten VK (%)", tiefs="Mindest-Tiefs", erh="Erholung (%)", flut="Flut-Grenze (% Bestand)",
             fall="Tage fallend (ab)", rend="Rendite (%)", minGewinn="Gewinn je Vorschlag (Kupfer)", minUmsatz="Verkäufe/Tag (min)")


def lern_dip(pfad):
    if not pfad or not os.path.exists(pfad):
        return {}
    t = open(pfad, encoding="utf-8").read()
    m = re.search(r"\bdip\s*=\s*\{([^}]*)\}", t)
    out = {}
    if m:
        for k, v in re.findall(r"(\w+)\s*=\s*(-?[\d.]+)", m.group(1)):
            out[k] = float(v)
    return out


def gew_median(paare):
    paare = sorted(p for p in paare if p[1] > 0)
    ges = sum(m for _, m in paare)
    if not ges:
        return None
    lauf = 0
    for preis, m in paare:
        lauf += m
        if lauf >= ges / 2:
            return preis
    return paare[-1][0]


def laden(ordner):
    dateien = sorted(glob.glob(os.path.join(ordner, "20*.csv")))
    roh = defaultdict(dict)  # item -> stunde -> (min, stueck, vs, vpm)
    stunden = set()
    for d in dateien:
        with open(d, newline="", encoding="utf-8") as f:
            for z in csv.DictReader(f):
                t = dt.datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ").replace(minute=0)
                stunden.add(t)
                def zz(k):
                    x = z.get(k)
                    try:
                        return float(x) if x not in (None, "") else np.nan
                    except ValueError:
                        return np.nan
                vs = zz("verkauf_schaetzung") if z.get("zurueckgezogen") not in (None, "") else np.nan
                roh[int(z["item_id"])][t] = (zz("min"), zz("stueck"), vs, zz("verkauf_preis_median"), zz("stueck_bis_5pct"))
    # durchgehende Stundenachse (fehlende Stunden = keine Daten), damit 24/48/168 Std. echte Stunden sind
    H, t = [], min(stunden)
    while t <= max(stunden):
        H.append(t); t += dt.timedelta(hours=1)
    idx = {t: i for i, t in enumerate(H)}
    arr = {}
    for iid, d in roh.items():
        a = np.full((len(H), 5), np.nan)
        for t, v in d.items():
            a[idx[t]] = v
        arr[iid] = a
    return H, arr


P_TREND = -10
STAPEL = None  # Item-IDs mit Stapelgröße > 1 (aus stamm.json; None = alle)


def merkmale(H, arr):
    """Alle Kandidaten (Preis ≤ 92 % vom echten VK) mit Merkmalen und Ergebnis."""
    n = len(H)
    ende = n - 48  # Entscheidungen nur, wo 48 Std. Zukunft bekannt sind
    start = max(7 * 24, ende - 7 * 24)
    out = []
    for iid, a in arr.items():
        if STAPEL is not None and iid not in STAPEL:
            continue
        mn, st, vs, vpm, b5 = a[:, 0], a[:, 1], a[:, 2], a[:, 3], a[:, 4]
        if np.nansum(vs[max(0, ende - 168):ende]) / 7 < 10:
            continue
        for h in range(start, ende):
            p = mn[h]
            if not np.isfinite(p) or p < 100:
                continue
            w0 = max(0, h - 168)
            sel = np.isfinite(vpm[w0:h + 1]) & np.isfinite(vs[w0:h + 1]) & (vs[w0:h + 1] > 0)
            if sel.sum() < 5:
                continue
            vp = gew_median(list(zip(vpm[w0:h + 1][sel], vs[w0:h + 1][sel])))
            if not vp or p > vp * 0.92:
                continue
            m = []
            for k in range(14):
                seg = mn[max(0, h + 1 - 24 * (k + 1)):h + 1 - 24 * k]
                seg = seg[np.isfinite(seg)]
                m.append(float(np.median(seg)) if len(seg) else None)
            ms7 = [x for x in m[:7] if x is not None]
            if len(ms7) < 3:
                continue
            m7 = float(np.median(ms7))
            fall = 0
            for k in range(len(m) - 1):
                if m[k] is not None and m[k + 1] is not None and m[k] < m[k + 1]:
                    fall += 1
                else:
                    break
            # Tiefs/erholt wie kennzahlen.py (14 Tage, Tief ≤ 85 % vom Wochenmedian, erholt binnen 12 Std. ≥ 95 %)
            dip = erh = 0
            anf = None
            for j in range(max(0, h - 336), h + 1):
                x = mn[j]
                if not np.isfinite(x):
                    continue
                if anf is not None:
                    if x >= m7 * 0.95:
                        erh += 1; anf = None
                    elif j - anf > 12:
                        anf = None
                if anf is None and x <= m7 * 0.85:
                    dip += 1; anf = j
            if anf is not None and h - anf < 12:
                dip -= 1
            bs = st[w0:h + 1]; bs = bs[np.isfinite(bs)]
            sta = float(np.median(bs)) if len(bs) >= 24 else None
            flut = (st[h] / sta * 100) if (sta and np.isfinite(st[h])) else 100
            vt = float(np.nansum(vs[w0:h + 1]) / 7)
            tr3 = ((m[0] / m[3] - 1) * 100) if (m[0] and len(m) > 3 and m[3]) else 0
            ref = min(vp, m[0]) if (tr3 <= P_TREND and m[0]) else vp
            ziel = min(ref, m7 * 1.15)
            # Ergebnis: echte Verkäufe in 48 Std.
            ok = False
            for j in range(h + 1, h + 49):
                if np.isfinite(vpm[j]) and vpm[j] >= ziel and np.isfinite(vs[j]) and vs[j] > 0:
                    ok = True; break
            erl = ziel if ok else (vpm[h + 48] if np.isfinite(vpm[h + 48]) else mn[h + 48])
            if not np.isfinite(erl):
                continue
            out.append(dict(h=h, t=H[h].isoformat(), id=iid, p=p, vp=ref, m7=m7, rabatt=(1 - p / ref) * 100, dip=dip, erh=erh,
                            flut=flut, fall=fall, vt=vt, ziel=ziel, da=(float(b5[h]) if np.isfinite(b5[h]) else 1.0), rend=(int(ziel * 0.95) - p) / p * 100, ok=ok, erl=float(erl)))
    return out, start, ende


def pruefe(k, P):
    """None = Dip-Kauf, sonst Name der (ersten) Regel, die sperrt."""
    if k["rabatt"] < P["rabatt"]: return "rabatt"
    if k["vt"] < P["minUmsatz"]: return "minUmsatz"
    if k["dip"] < P["tiefs"]: return "tiefs"
    if k["erh"] * 100 < k["dip"] * P["erh"]: return "erh"
    if k["flut"] >= P["flut"]: return "flut"
    if k["fall"] >= P["fall"]: return "fall"
    if k["rend"] < P["rend"]: return "rend"
    if (int(k["ziel"] * 0.95) - k["p"]) * menge(k, P) < P["minGewinn"]: return "minGewinn"
    return None


GOLD = int(os.environ.get("GF_GOLD", "600000"))   # Gold auf Ser (Kupfer) – 2.89 rechnet die Menge nach Gold


def menge(k, P):
    # wie im Addon 2.89 (GF.dipPruefen): Einsatz bis 25 % vom Gold, bewährte Erholung (>= 3 Tiefs, >= 80 % erholt) bis 50 %;
    # höchstens 60 % vom Tagesabsatz; nie weniger als die alte Menge (Anteil vom Absatz, max); dann begrenzt aufs Angebot am
    # Tiefpreis (stueck_bis_5pct ~ GF.mengeBis); kein einzelner Kauf über 50 % vom Gold
    kb = max(1, k["p"])
    bewaehrt = k.get("dip", 0) >= 3 and k.get("erh", 0) * 100 >= k.get("dip", 0) * 80
    n = int(GOLD * (50 if bewaehrt else 25) / 100 / kb)
    n = min(n, int(k["vt"] * 0.6))
    n = max(1, n, int(min(P["max"], k["vt"] * P["anteil"] / 100)))
    n = min(n, int(k.get("da", 1)) or 1, int(GOLD * 0.5 / kb))
    return max(1, n)


def spielen(kand, P, von, bis):
    """Käufe nach Regel P im Stundenbereich [von, bis): je Item höchstens ein Kauf pro 24 Std."""
    letzt, kaeufe = {}, []
    for k in kand:
        if not (von <= k["h"] < bis) or pruefe(k, P):
            continue
        if k["h"] - letzt.get(k["id"], -999) < 24:
            continue
        letzt[k["id"]] = k["h"]
        n = menge(k, P)
        kaeufe.append(dict(k, n=n, gold=(k["erl"] * 0.95 - k["p"]) * n))
    return kaeufe


def summe(kaeufe):
    if not kaeufe:
        return dict(n=0, quote=0, gold=0, verlust=0)
    g = [x["gold"] for x in kaeufe]
    return dict(n=len(kaeufe), quote=round(100 * sum(x["ok"] for x in kaeufe) / len(kaeufe), 1),
                gold=round(sum(g)), verlust=round(sum(x for x in g if x < 0)))


def geld(c):
    c = int(round(c)); s = "-" if c < 0 else ""; c = abs(c)
    g, si, k = c // 10000, (c // 100) % 100, c % 100
    return s + (f"{g}g " if g else "") + (f"{si}s " if (si or g) else "") + f"{k}c"


def main():
    aus = sys.argv[sys.argv.index("--aus") + 1] if "--aus" in sys.argv else "."
    args = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and sys.argv[i - 1] != "--aus"]
    daten = args[0] if args else "."
    lern = args[1] if len(args) > 1 and not args[1].startswith("--") else os.path.join(daten, "GoldForever_Lernen.lua")
    P = dict(DIP)
    for k, v in lern_dip(lern).items():
        if k in P:
            P[k] = max(LEIT[k][0], min(LEIT[k][1], v))
    global P_TREND, STAPEL
    P_TREND = P["trendRef"]
    try:  # nur Stapelware wie im Addon (GF.istRohstoff): Ausrüstung (Waffe/Rüstung) raus
        st_ = json.load(open(os.path.join(daten, "basis", "stamm.json"), encoding="utf-8"))
        STAPEL = {int(k) for k, v in st_.items() if isinstance(v, dict) and str(k).isdigit() and v.get("k") not in ("Rüstung", "Waffe", "Rezept", "Behälter", "Schlüssel", "Köcher")}
    except Exception:
        STAPEL = None
    H, arr = laden(daten)
    kand, start, ende = merkmale(H, arr)
    kand.sort(key=lambda k: k["h"])
    mitte = start + (ende - start) // 2
    try:
        namen = {int(k): v.get("n") for k, v in json.load(open(os.path.join(daten, "basis", "stamm.json"), encoding="utf-8")).items()
                 if isinstance(v, dict) and str(k).isdigit()}
    except Exception:
        namen = {}

    jetzt_l, jetzt_p = summe(spielen(kand, P, start, mitte)), summe(spielen(kand, P, mitte, ende))
    # Varianten: jede Stellschraube eine Stufe hoch/runter (innerhalb der Leitplanken)
    varianten = []
    for k, sch in SCHRITT.items():
        for r in (-1, 1):
            neu = P[k] + r * sch
            if not (LEIT[k][0] <= neu <= LEIT[k][1]):
                continue
            Q = dict(P); Q[k] = neu
            l, p = summe(spielen(kand, Q, start, mitte)), summe(spielen(kand, Q, mitte, ende))
            varianten.append(dict(k=k, alt=P[k], neu=neu, lern=l, pruef=p))
    # Empfehlung: besser beim Lernen UND beim Prüfen, Quote ≥ 85 %, ≥ 10 Käufe, Verlust nicht deutlich schlechter
    best = None
    for v in varianten:
        l, p = v["lern"], v["pruef"]
        plus = (l["gold"] - jetzt_l["gold"]) + (p["gold"] - jetzt_p["gold"])
        if l["gold"] > jetzt_l["gold"] and p["gold"] >= jetzt_p["gold"] and p["quote"] >= 85 and (l["n"] + p["n"]) >= 10 \
                and (p["verlust"] - jetzt_p["verlust"]) >= -0.25 * max(0, p["gold"] - jetzt_p["gold"]) and plus > 0:
            if not best or plus > best["plus"]:
                best = dict(v, plus=plus)
    # Blockaden: gute Gelegenheiten (verkauft), die genau EINE Regel sperrt – gesamtes Fenster
    blk = defaultdict(lambda: [0, 0.0])
    letzt = {}
    for k in kand:
        g = pruefe(k, P)
        if not g or not k["ok"] or k["h"] - letzt.get(k["id"], -999) < 24:
            continue
        nur = [r for r in ("rabatt", "minUmsatz", "tiefs", "erh", "flut", "fall", "rend", "minGewinn") if pruefe(k, dict(P, **{r: (-1e9 if r not in ("flut", "fall") else 1e9)})) is None]
        if len(nur) == 1:
            letzt[k["id"]] = k["h"]
            blk[nur[0]][0] += 1
            blk[nur[0]][1] += (k["erl"] * 0.95 - k["p"]) * menge(k, P)
    # Tag −3 (letzter Tag mit bekanntem Ergebnis)
    tag3 = summe(spielen(kand, P, ende - 24, ende))

    zeilen = []
    zeilen.append(f"# Labor {H[-1]:%d.%m. %H:00} UTC – Dip-Kauf-Regel auf echten Daten")
    zeilen.append(f"Fenster {H[start]:%d.%m. %H}h – {H[ende]:%d.%m. %H}h (Ergebnis je Kauf nach 48 Std. bekannt), Lernen bis {H[mitte]:%d.%m. %H}h, danach Prüfen.")
    zeilen.append("Regel jetzt: " + ", ".join(f"{k}={P[k]:g}" for k in SCHRITT))
    zeilen.append("")
    zeilen.append(f"## Ergebnis der Regel (absolut zu optimistisch: kein Gold-Limit, kauft zum billigsten Angebot)")
    for nm, s in (("Lernen", jetzt_l), ("Prüfen", jetzt_p), (f"Tag −3 ({H[ende - 24]:%d.%m.})", tag3)):
        zeilen.append(f"- {nm}: {s['n']} Käufe, {s['quote']} % verkauft, {geld(s['gold'])}, Verluste {geld(s['verlust'])}")
    zeilen.append("")
    zeilen.append("## Blockaden (gute Gelegenheiten, die NUR diese Regel sperrt)")
    for r, (anz, gold) in sorted(blk.items(), key=lambda x: -x[1][1])[:6]:
        zeilen.append(f"- {NAMEN.get(r, r)}: {anz} Käufe, {geld(gold)} entgangen")
    if not blk:
        zeilen.append("- keine")
    zeilen.append("")
    zeilen.append("## Stellschrauben ±1 Stufe (Lernen | Prüfen)")
    for v in sorted(varianten, key=lambda v: -(v["lern"]["gold"] + v["pruef"]["gold"]))[:8]:
        l, p = v["lern"], v["pruef"]
        zeilen.append(f"- {v['k']} {v['alt']:g}→{v['neu']:g}: {l['n']}/{geld(l['gold'])} | {p['n']}/{p['quote']} %/{geld(p['gold'])}, Verl. {geld(p['verlust'])}")
    zeilen.append("")
    if best:
        zeilen.append(f"## EMPFEHLUNG: regel.dip.{best['k']} = {best['neu']:g} (statt {best['alt']:g}) – Lernen {geld(best['lern']['gold'] - jetzt_l['gold'])} mehr, Prüfen {geld(best['pruef']['gold'] - jetzt_p['gold'])} mehr, Quote {best['pruef']['quote']} %")
    else:
        zeilen.append("## EMPFEHLUNG: keine Änderung (keine Stufe ist beim Lernen UND Prüfen klar besser)")
    # beste Einzelkäufe zur Anschauung
    kp = sorted(spielen(kand, P, mitte, ende), key=lambda x: -x["gold"])[:5]
    if kp:
        zeilen.append("")
        zeilen.append("## Beispiele (Prüfen, beste)")
        for x in kp:
            zeilen.append(f"- {namen.get(x['id'], x['id'])}: {x['n']}× zu {geld(x['p'])}, Ziel {geld(x['ziel'])}, {'verkauft' if x['ok'] else 'Notverkauf'} {geld(x['gold'])}")
    os.makedirs(aus, exist_ok=True)
    open(os.path.join(aus, "labor.md"), "w", encoding="utf-8").write("\n".join(zeilen) + "\n")
    json.dump(dict(stand=H[-1].isoformat(), regel=P, lernen=jetzt_l, pruefen=jetzt_p, tag3=tag3,
                   blockaden={k: dict(n=v[0], gold=round(v[1])) for k, v in blk.items()},
                   varianten=varianten, empfehlung=best and {k: best[k] for k in ("k", "alt", "neu", "plus")}),
              open(os.path.join(aus, "labor.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
    print("\n".join(zeilen))


if __name__ == "__main__":
    main()
