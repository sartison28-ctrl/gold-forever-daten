"""Verkauf vs. Markt danach (#184, Alex 07.12. 11:42: Push „Kriecherfleisch 72× zu 3s 99c verkauft, billigstes jetzt 6s 22c“ –
„das sollte auch gespeichert werden und mit in die Analyse“).

Für jeden echten Verkauf aus dem Bilanz-Buch: Erlös je Stück (nach Gebühr) gegen den Markt danach aus den GitHub-Stunden-Daten
(billigstes Angebot `min`, nach 5 % Gebühr gerechnet): nach 1 Std., höchstes in 6 Std., Median über 24 Std.
„zu billig“ = Median 24 Std. nach Gebühr ≥ 10 % über dem eigenen Erlös; „liegen gelassen“ = (Median 24 Std. − Erlös) × Stück, nur wo positiv; „netto“ = dasselbe mit den Fällen, in denen
du teurer verkauft hast als der Markt danach (ehrliche Summe).
Quelle des Verkaufs = Quelle des Kaufs (FIFO wie lernen.py).

Schwächen: das eigene Angebot war oft das billigste – nach dem Verkauf steigt `min` darum fast immer etwas (Teil des Effekts ist
also normal); Stunden-Daten (4 Läufe/Std. erst seit 06.12.); Erlös aus dem Buch = was im Briefkasten ankam.

Aufruf: python3 labor/verkauf_nachher.py <SV|zustand> [--tage 21] [--daten daten/113] [--json aus.json]"""
import argparse, csv, datetime as dt, glob, json, os, statistics as st, sys
from collections import defaultdict, deque
sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as E


def berechnen(buch, ordner, tage, jetzt=None):
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc).timestamp()
    ab = jetzt - tage * 86400
    buch = sorted((x for x in buch if x["art"] in ("kauf", "verk") and (x["n"] or 0) > 0), key=lambda x: x["t"])
    lager = defaultdict(deque); verk = []
    for x in buch:
        if x["art"] == "kauf":
            lager[x["id"]].append([x["n"], x.get("r") or "handkauf"])
        else:
            q, rest, L = defaultdict(int), x["n"], lager[x["id"]]
            while rest > 0 and L:
                m = min(rest, L[0][0]); q[L[0][1]] += m; L[0][0] -= m; rest -= m
                if L[0][0] <= 0: L.popleft()
            if x["t"] >= ab:
                verk.append({"t": x["t"], "id": x["id"], "n": x["n"], "erl": x["betrag"] / x["n"],
                             "q": max(q, key=q.get) if q else "unbekannt"})
    ids = {v["id"] for v in verk}
    reihe = defaultdict(list)
    tag0 = dt.datetime.fromtimestamp(ab - 86400, dt.timezone.utc).date()
    for d in sorted(glob.glob(os.path.join(ordner, "20*.csv"))):
        try: tag = dt.date.fromisoformat(os.path.basename(d)[:10])
        except ValueError: continue
        if tag < tag0: continue
        with open(d, newline="", encoding="utf-8") as f:
            for z in csv.DictReader(f):
                try: iid = int(z["item_id"]); m = int(z["min"] or 0)
                except (ValueError, KeyError): continue
                if iid in ids and m > 0:
                    t = dt.datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc).timestamp()
                    reihe[iid].append((t, m))
    for r in reihe.values(): r.sort()
    faelle = []
    for v in verk:
        r = reihe.get(v["id"], [])
        nach = [m for t, m in r if v["t"] < t <= v["t"] + 86400]
        if len(nach) < 3: continue
        n1 = next((m for t, m in r if t >= v["t"] + 3600), None)
        h6 = max((m for t, m in r if v["t"] < t <= v["t"] + 6 * 3600), default=None)
        med = st.median(nach) * 0.95
        faelle.append({**v, "nach1": round(n1 * 0.95) if n1 else None, "hoch6": round(h6 * 0.95) if h6 else None, "med24": round(med),
                       "zu_billig": med >= v["erl"] * 1.10, "liegen": max(0, round((med - v["erl"]) * v["n"])),
                       "diff": round((med - v["erl"]) * v["n"])})
    return faelle

def zusammenfassen(faelle):
    Q = defaultdict(lambda: {"n": 0, "billig": 0, "liegen": 0, "erl": 0.0, "diff": 0})
    for f in faelle:
        for k in (f["q"], "gesamt"):
            q = Q[k]; q["n"] += 1; q["billig"] += 1 if f["zu_billig"] else 0; q["liegen"] += f["liegen"]; q["diff"] += f["diff"]; q["erl"] += f["erl"] * f["n"]
    return {k: {"verkaeufe": q["n"], "zu_billig_proz": round(q["billig"] / q["n"] * 100) if q["n"] else 0,
                "liegen_proz": round(q["liegen"] / q["erl"] * 100, 1) if q["erl"] else 0, "liegen": q["liegen"],
                "netto_proz": round(q["diff"] / q["erl"] * 100, 1) if q["erl"] else 0, "netto": q["diff"]} for k, q in Q.items()}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("sv"); ap.add_argument("--tage", type=int, default=21)
    ap.add_argument("--daten", default=os.path.join(os.path.dirname(__file__), "..", "daten", "113")); ap.add_argument("--json", default="")
    a = ap.parse_args()
    S = E.sv_lesen(a.sv)
    F = berechnen(S["buch"], a.daten, a.tage)
    Z = zusammenfassen(F)
    g = lambda c: f"{int(c) // 10000}g {int(c) % 10000 // 100}s {int(c) % 100}c"
    print(f"Verkäufe {a.tage} Tage mit Marktdaten danach: {len(F)}")
    for k, z in sorted(Z.items(), key=lambda x: -x[1]["liegen"]):
        print(f"  {k:<12} {z['verkaeufe']:4d} Verkäufe · zu billig {z['zu_billig_proz']:3d} % · liegen gelassen {g(z['liegen'])} ({z['liegen_proz']} %) · netto {'+' if z['netto'] >= 0 else '−'}{g(abs(z['netto']))} ({z['netto_proz']} %)")
    print("Größte 10:")
    for f in sorted(F, key=lambda x: -x["liegen"])[:10]:
        print(f"  {dt.datetime.fromtimestamp(f['t']):%d.%m. %H:%M} {f['id']:>6} {f['n']:4d}× Erlös {g(f['erl'])} · Markt 24 Std. {g(f['med24'])} · liegen {g(f['liegen'])} ({f['q']})")
    if a.json:
        json.dump({"stand": int(dt.datetime.now(dt.timezone.utc).timestamp()), "tage": a.tage, "zusammen": Z, "faelle": F},
                  open(a.json, "w", encoding="utf-8"), ensure_ascii=False)
