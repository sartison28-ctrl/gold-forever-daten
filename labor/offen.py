"""#161 (Alex 07.12. 00:10: „diese Meldung habe ich heute bestimmt schon 3 mal korrigiert – wann hört dieser Fehler auf?“):
EINZIGES Werkzeug für die Bewertung offener Ware in Wächter, Wochenanalyse und Chat (Grundregel 18).

Maßstab „Wert“ = echter Verkaufspreis der letzten 3 Std. mit Verkäufen (Märkte springen, z. B. Khadgars Schnurrbart 06.12.:
24-Std.-Median 7s 50c, zuletzt 14s 97c, Alex verkauft zu 14s 99c). Urteil: „Gewinn möglich“, wenn in 24 Std. ≥ 10 % der verkauften
Stück zu einem Preis ≥ EK/0,95 gingen; „unter EK“ nur, wenn praktisch niemand über dem Break-even gekauft hat. Das billigste Angebot wird NUR als Info gezeigt (mit Tiefe), nie zum Urteil
„über/unter EK“ genutzt – eine einzelne Billig-Auktion sagt nichts darüber, wozu verkauft wird (Muster #144/#147/#155/#161).

Aufruf: python3 labor/offen.py <SV> [--daten daten/113] [--alle]"""
import argparse, csv, datetime as dt, glob, json, os, subprocess, tempfile
from collections import defaultdict, deque

ap = argparse.ArgumentParser(); ap.add_argument("sv"); ap.add_argument("--alle", action="store_true")
ap.add_argument("--daten", default=os.path.join(os.path.dirname(__file__), "..", "daten", "113"))
a = ap.parse_args()
LUA = r'''dofile(arg[1]); io.write("[") local k=0
for _, x in ipairs(((GoldForeverDB.bilanz or {}).buch) or {}) do if (x.art=="kauf" or x.art=="verk") and x.id and (x.n or 0)>0 then k=k+1
io.write((k>1 and "," or "")..string.format('{"a":"%s","t":%d,"id":%d,"n":%d,"b":%d,"r":"%s"}',x.art,x.t,x.id,x.n,x.betrag or 0,tostring(x.r or (x.v and "vorschlag") or "eigen"))) end end io.write("]")'''
f = tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False); f.write(LUA); f.close()
B = sorted(json.loads(subprocess.run(["texlua", f.name, a.sv], capture_output=True, text=True, check=True).stdout), key=lambda x: x["t"])
L = defaultdict(deque)
for x in B:
    if x["a"] == "kauf":
        L[x["id"]].append([x["n"], -x["b"] / x["n"], x["t"], x["r"]])
    else:
        n = x["n"]
        while n and L[x["id"]]:
            l = L[x["id"]][0]; m = min(n, l[0]); l[0] -= m; n -= m
            if l[0] == 0: L[x["id"]].popleft()
offen = {i: [l for l in q if l[0] > 0] for i, q in L.items()}
offen = {i: q for i, q in offen.items() if q}
stand = max(x["t"] for x in B)

# Markt: letzte 24 Std. je Item
V = defaultdict(list); P25 = {}; MIN = {}; ZEIT = None
for d in sorted(glob.glob(os.path.join(a.daten, "20*.csv")))[-2:]:
    with open(d, newline="", encoding="utf-8") as fh:
        for z in csv.DictReader(fh):
            i = int(z["item_id"])
            if i not in offen: continue
            t = dt.datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
            ZEIT = max(ZEIT or t, t)
            vn = float(z["verkauf_schaetzung"] or 0); vp = float(z["verkauf_preis_median"] or 0)
            if vn > 0 and vp > 0: V[i].append((t, vp, vn))
            if z["p25"]: P25[i] = float(z["p25"])
            if z["min"]: MIN[i] = (float(z["min"]), int(z["stueck_bis_5pct"] or 0))


def median(vv):
    vv = sorted(vv); halb = sum(n for _, n in vv) / 2; s = 0
    for p, n in vv:
        s += n
        if s >= halb: return p


def wert(i):
    """(jetzt, tag, text): jetzt = Verkaufspreis der letzten 3 Std. mit Verkäufen, tag = Median 24 Std."""
    tag = [(p, n) for t, p, n in V[i] if (ZEIT - t).total_seconds() <= 24 * 3600]
    jetzt = sorted((t, p, n) for t, p, n in V[i])[-3:]
    jetzt = [(p, n) for t, p, n in jetzt if (ZEIT - t).total_seconds() <= 24 * 3600]
    if tag: return median(jetzt), median(tag), "verkauft"
    if i in P25: return None, P25[i], "keine Verkäufe – p25 Angebote"
    return None, None, "keine Daten"


def geld(c):
    s = "−" if c < 0 else ""; c = abs(int(round(c))); return f"{s}{c // 10000}g {c // 100 % 100}s {c % 100}c"


st = json.load(open(os.path.join(a.daten, "basis", "stamm.json"), encoding="utf-8"))
zeilen = []
for i, q in offen.items():
    n = sum(l[0] for l in q); ek = sum(l[0] * l[1] for l in q) / n; alt = (stand - min(l[2] for l in q)) / 3600
    wj, wt, quelle = wert(i)
    w = wj or wt
    # Urteil (#161): Gab es in den letzten 24 Std. echte Käufer zu einem Preis, der nach Gebühr über dem EK liegt?
    tag = [(p, nn) for t, p, nn in V[i] if (ZEIT - t).total_seconds() <= 24 * 3600]
    break_even = ek / 0.95
    hoch = max((p for p, nn in tag), default=None)
    anteil = sum(nn for p, nn in tag if p >= break_even) / max(1, sum(nn for _, nn in tag)) if tag else 0
    if not tag: urteil = "keine Verkäufe"
    elif anteil >= 0.10: urteil = f"Gewinn möglich ({anteil*100:.0f} % der Verkäufe ≥ {geld(break_even)}, bis {geld(hoch)})"
    else: urteil = f"unter EK (nur {anteil*100:.0f} % der Verkäufe ≥ {geld(break_even)})"
    erg = (max(w or 0, hoch or 0) * 0.95 - ek) * n if (w or hoch) else None
    zeilen.append((n * ek, (st.get(str(i)) or {}).get("n", str(i)), n, ek, w, quelle, erg, MIN.get(i), alt, q[0][3], wt, urteil))
print(f"Offene Ware (Buch bis {dt.datetime.fromtimestamp(stand, dt.timezone.utc):%d.%m. %H:%M} UTC, Markt bis {ZEIT:%d.%m. %H:%M} UTC)")
print("Urteil = gab es in 24 Std. echte Käufer über deinem Break-even (EK/0,95)? ≥ 10 % der verkauften Stück → „Gewinn möglich“. „billigstes“ nur Info, nie Urteil. Datenstand stündlich – im AH vor dir gilt immer das, was du siehst.\n")
for ek_g, name, n, ek, w, quelle, erg, mn, alt, r, wt, urteil in sorted(zeilen, key=lambda z: -z[0])[: None if a.alle else 20]:
    print(f"{name[:34]:34s} {n:5d} EK {geld(ek):>11} zuletzt verkauft {geld(w) if w else '?':>11} (24 Std. {geld(wt) if wt else '?'}) → bestes {geld(erg) if erg is not None else '?':>12} · {urteil} "
          f"| billigstes {geld(mn[0]) if mn else '?'} ({mn[1] if mn else 0} Stk bis +5 %) | {alt:.0f} Std. {r} · {quelle}")
summe = sum(z[6] for z in zeilen if z[6] is not None)
print(f"\nGesamt EK {geld(sum(z[0] for z in zeilen))} · zum echten Verkaufspreis nach Gebühr {geld(summe)}")
