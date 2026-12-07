"""Kapitalbindung je Item: Top-Items und Bremser (#192, Alex 07.12. 20:19/20:26 „lange Kapitalbindung = keine geilen Trades“).

Kennzahl je Item = Gewinn je Gold-Tag (Gewinn nach Gebühr ÷ Σ EK × Haltetage, FIFO aus dem Bilanz-Buch).
Walk-Forward: Klassen auf den älteren Verkäufen gebildet (bis Stichtag), an den neueren Verkäufen derselben Items geprüft.
Gesucht: Grenzen (Top ab X %/Tag, Bremser unter Y %/Tag oder Verlust), bei denen sich die Klassen in der Prüfzeit wirklich
unterscheiden (Top besser als Rest, Bremser schlechter) – nur dann EMPFEHLUNG mit diesen Werten.
Event-/Raid-Ware (r = dunkelmond, raid, raid-zutat, event) zählt nie als Bremser.
Schwächen: wenig Wiederholungen je Item (≥ 2 Verkaufs-Posten nötig), 3 Wochen Daten; Haltetage ab Kauf, nicht ab Einstellen.
Aufruf: python3 labor/kapital.py <SV|zustand> [--stichtag JJJJ-MM-TT] [--json aus.json]"""
import argparse, datetime as dt, json, os, statistics as st, sys
from collections import defaultdict, deque
sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as E

EVENT = {"dunkelmond", "raid", "raid-zutat", "raidzutat", "event"}

def verkaeufe(buch):
    b = sorted((x for x in buch if x["art"] in ("kauf", "verk") and (x["n"] or 0) > 0), key=lambda x: x["t"])
    L, out = defaultdict(deque), []
    for x in b:
        if x["art"] == "kauf":
            L[x["id"]].append([x["n"], -x["betrag"] / x["n"], x["t"], x.get("r") or "hand"])
        else:
            je, rest = x["betrag"] / x["n"], x["n"]
            while rest > 0 and L[x["id"]]:
                p = L[x["id"]][0]; m = min(rest, p[0]); tage = max(0.04, (x["t"] - p[2]) / 86400)
                out.append({"t": x["t"], "id": x["id"], "n": m, "g": m * (je - p[1]), "ek": m * p[1], "gt": m * p[1] * tage, "r": p[3]})
                p[0] -= m; rest -= m
                if p[0] <= 0: L[x["id"]].popleft()
    return out

def klassen(V, top, brems, min_posten=2):
    I = defaultdict(lambda: {"g": 0, "gt": 0, "p": 0, "event": False})
    for v in V:
        r = I[v["id"]]; r["g"] += v["g"]; r["gt"] += v["gt"]; r["p"] += 1; r["event"] |= v["r"] in EVENT
    K = {}
    for i, r in I.items():
        if r["p"] < min_posten or r["gt"] <= 0: continue
        rt = r["g"] / r["gt"] * 100
        if rt >= top: K[i] = ("top", rt)
        elif brems is not None and (rt < brems or r["g"] < 0) and not r["event"]: K[i] = ("bremser", rt)
    return K

def rend(V):
    gt = sum(v["gt"] for v in V); return (sum(v["g"] for v in V) / gt * 100) if gt > 0 else None

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("sv"); ap.add_argument("--stichtag", default=""); ap.add_argument("--json", default="")
    a = ap.parse_args()
    V = verkaeufe(E.sv_lesen(a.sv)["buch"])
    if not V: print("kapital: keine Verkäufe"); sys.exit(0)
    t0, t1 = V[0]["t"], V[-1]["t"]
    stich = dt.datetime.fromisoformat(a.stichtag).timestamp() if a.stichtag else t0 + (t1 - t0) * 0.6
    lern = [v for v in V if v["t"] < stich]; pruef = [v for v in V if v["t"] >= stich]
    print(f"kapital: {len(V)} Verkaufs-Posten, Lernen bis {dt.datetime.fromtimestamp(stich):%d.%m. %H:%M} ({len(lern)}), Prüfen danach ({len(pruef)}); gesamt {rend(V):.1f} % Gewinn je Gold-Tag")
    best = bestB = None
    for top in (10, 20, 30, 50, 100):
        for brems in (1, 2, 5, 10):
            if brems >= top: continue
            K = klassen(lern, top, brems)
            P = defaultdict(list)
            for v in pruef: P[K.get(v["id"], ("rest", 0))[0]].append(v)
            rt, rb, rr = rend(P["top"]), rend(P["bremser"]), rend(P["rest"] + P["top"] + P["bremser"])
            nt, nb = len(P["top"]), len(P["bremser"])
            print(f"  Top ≥ {top:3d} %/Tag · Bremser < {brems:2d} %/Tag: Prüfzeit Top {rt if rt is not None else float('nan'):6.1f} % (n={nt}) · Bremser {rb if rb is not None else float('nan'):6.1f} % (n={nb}) · alle {rr:6.1f} %")
            if rt is not None and nt >= 10 and rt > rr and (best is None or rt - rr > best[0]): best = (rt - rr, top, rt, rr, nt)
            if rb is not None and nb >= 5 and rb < rr and (bestB is None or rr - rb > bestB[0]): bestB = (rr - rb, brems, rb, rr, nb)
    if best:
        print(f"EMPFEHLUNG: top ≥ {best[1]} %/Tag (Prüfzeit Top {best[2]:.1f} % gegen alle {best[3]:.1f} %, n={best[4]})")
    else:
        print("Ergebnis Top: keine Grenze, bei der Top-Items in der Prüfzeit besser sind (n ≥ 10)")
    if bestB:
        print(f"EMPFEHLUNG: bremser < {bestB[1]} %/Tag oder Verlust (Prüfzeit Bremser {bestB[2]:.1f} % gegen alle {bestB[3]:.1f} %, n={bestB[4]})")
    else:
        print("Ergebnis Bremser: nicht prüfbar – Bremser-Items wurden danach (fast) nicht wieder gekauft (n < 5); Bremser nur als Warnung aus offener Ware, keine automatische Strafe")
    if a.json:
        Kall = klassen(V, best[1] if best else 10 ** 9, bestB[1] if bestB else None)
        json.dump({"top": best[1] if best else None, "bremser": bestB[1] if bestB else None,
                   "item": {str(i): {"k": k, "rt": round(rt, 1)} for i, (k, rt) in Kall.items()}}, open(a.json, "w", encoding="utf-8"))
