"""V1 (Wächter 05.12., Alex „Ja“ 18:20): Prognose-Halten „Verlust begrenzen“ erst ab 36 Std. statt 12 Std.?
Je Prognose-Vorschlag (SV aktionen, r=prognose, 7 Tage), Einkauf = Marktpreis m zum Vorschlag (wie ergebnis.py):
  Auslöser (Ersatz für die Regel im Addon) = p25 4 Std. hintereinander unter EK + 5 %, frühestens ab Frist F.
  alt F=12 Std.: bei Auslösung zum p25 dieser Stunde verkaufen.
  neu F=36 Std.: Ziel mit echtem Absatz (>= 3 Stunden Verkäufe >= Ziel) vorher erreicht -> zum Ziel; sonst wie alt, nur ab 36 Std.
  Ohne Auslösung bis 72 Std.: beide gleich (Ziel oder Zeit) -> nicht gezählt.
Ergebnis je Stück nach 5 % Gebühr, Summe über alle Fälle (je 1 Stück, gleichgewichtet) und in % vom Einkauf.
Aufruf: python3 labor/verlust_frist.py <GoldForever.lua> [--stunden 168]"""
import argparse, datetime as dt, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import ergebnis as E

def lauf(v, reihe, frist_h, ende_h=72):
    t0 = dt.datetime.fromtimestamp(v["t"], dt.timezone.utc)
    ek = v.get("m")
    if not ek:   # ältere Vorschläge ohne m: p25 der Vorschlags-Stunde (wie ergebnis.py)
        nah = [x for x in reihe if abs((x[0] - t0).total_seconds()) <= 2 * 3600 and x[1]]
        ek = min(nah, key=lambda x: abs((x[0] - t0).total_seconds()))[1] if nah else v.get("p")
    v["ek"] = ek
    ziel = v.get("z") or (ek * 1.10 if ek else None)
    if not ek or not ziel:
        return None
    unter, ziel_n = 0, 0
    for t, p25, vn, vpm in reihe:
        h = (t - t0).total_seconds() / 3600
        if h <= 0:
            continue
        if h > ende_h:
            break
        if vn > 0 and vpm and vpm >= ziel:
            ziel_n += 1
            if ziel_n >= 3:
                return ("ziel", ziel * 0.95 - ek, h)
        if p25 and p25 < ek * 1.05 and h >= 12:
            unter += 1
            if unter >= 4 and h >= frist_h:
                return ("stop", p25 * 0.95 - ek, h)
        else:
            unter = 0
    return ("offen", None, None)

ap = argparse.ArgumentParser(); ap.add_argument("sv"); ap.add_argument("--daten", default="daten/113"); ap.add_argument("--stunden", type=int, default=168)
a = ap.parse_args()
S = E.sv_lesen(a.sv)
jetzt = dt.datetime.now(dt.timezone.utc)
ab = jetzt - dt.timedelta(hours=a.stunden)
vor, letzt = [], {}
for x in sorted((x for x in S["aktionen"] if x["a"] == "vorschl" and x.get("r") == "prognose" and x.get("id")), key=lambda x: x["t"]):
    t = dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)
    if t < ab or (jetzt - t).total_seconds() < 72 * 3600:   # nur abgeschlossene 72-Std.-Fenster
        continue
    if x["id"] in letzt and x["t"] - letzt[x["id"]] < 24 * 3600:
        continue
    letzt[x["id"]] = x["t"]; vor.append(x)
R = E.stunden_laden(a.daten, ab, {x["id"] for x in vor})
faelle = []
for v in vor:
    r12, r36 = lauf(v, R.get(v["id"], []), 12), lauf(v, R.get(v["id"], []), 36)
    if not r12 or r12[0] != "stop":
        continue   # nur Fälle, in denen die 12-Std.-Regel überhaupt verkauft hätte
    faelle.append((v, r12, r36))
print(f"Prognose-Vorschläge {a.stunden} Std. (abgeschlossen): {len(vor)} · davon „Verlust begrenzen“ mit 12 Std. ausgelöst: {len(faelle)}")
s12 = s36 = ek_s = 0
n_ziel = n_stop = n_offen = 0
for v, r12, r36 in faelle:
    ek = v["ek"]; ek_s += ek
    s12 += r12[1]
    if r36[0] == "ziel": n_ziel += 1; s36 += r36[1]
    elif r36[0] == "stop": n_stop += 1; s36 += r36[1]
    else: n_offen += 1; s36 += r12[1]   # konservativ: wie alt
    print(f"  {v['id']:>6}  EK {ek:>6}  alt {r12[1]:+7.0f}c ({r12[2]:.0f} Std.)  neu {r36[0]:5s} {(r36[1] if r36[1] is not None else r12[1]):+7.0f}c" + (f" ({r36[2]:.0f} Std.)" if r36[2] else ""))
if faelle:
    print(f"neu: Ziel doch erreicht {n_ziel} · später verkauft {n_stop} · offen {n_offen}")
    print(f"je Stück Summe: alt {s12:+.0f}c ({s12 / ek_s * 100:+.1f} % vom EK) · neu {s36:+.0f}c ({s36 / ek_s * 100:+.1f} % vom EK)")
