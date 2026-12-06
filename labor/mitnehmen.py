"""Regel-Prüfung „mitnehmen“ (#22, Core verkaufsPlan 2.89.1): unbekannte Items (noch nicht bewährt) sofort einstellen, sobald
nach Gebühr >= +5 % drin sind, statt auf das Ziel zu warten. Gerechnet an ECHTEN Käufen (Bilanz-Buch: echter EK, Ziel aus dem Kauf),
Vorrat/Raid ausgenommen (eigener Verkaufstag), Käufe älter als 80 Std.

Vergleich je Kauf:
  ohne      = halten bis Ziel (>= 3 Stunden Verkäufe >= Ziel), sonst nach 48 Std. zum üblichen Preis (wie kauf_ausstieg.py/#148)
  +s        = sobald billigstes Angebot (min) nach Gebühr >= EK×(1+s) und unter Ziel: für min einstellen; verkauft, wenn in den
              nächsten 8 Std. Verkäufe zum Preis >= min stattfinden, sonst weiter wie „ohne“
„unbekannt“ (Näherung für GF.erfahrung().bewaehrt): weniger als 2 frühere Käufe desselben Items im Buch.
Aufruf: python3 labor/mitnehmen.py <SV> [--ab JJJJ-MM-TT] [--bis JJJJ-MM-TT] [--daten daten/113]"""
import argparse, csv, datetime as dt, glob, json, os, statistics as st, subprocess, sys, tempfile
from collections import defaultdict
sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as E
ns = {"__file__": os.path.join(os.path.dirname(__file__), "prognose_ausstieg.py")}
exec(open(ns["__file__"], encoding="utf-8").read().split("ap = argparse")[0], ns); lauf = ns["lauf"]

ap = argparse.ArgumentParser(); ap.add_argument("sv"); ap.add_argument("--ab", default=""); ap.add_argument("--bis", default=""); ap.add_argument("--daten", default=os.path.join(os.path.dirname(__file__), "..", "daten", "113"))
a = ap.parse_args()
LUA = r'''dofile(arg[1]); io.write("[") local k=0
for _, x in ipairs(((GoldForeverDB.bilanz or {}).buch) or {}) do if (x.art=="kauf" or x.art=="verk") and x.id and (x.n or 0)>0 then k=k+1
io.write((k>1 and "," or "")..string.format('{"a":"%s","t":%d,"id":%d,"n":%d,"b":%d,"z":%d,"r":"%s"}',x.art,x.t,x.id,x.n,x.betrag or 0,x.ziel or 0,tostring(x.r or (x.v and "vorschlag") or "eigen"))) end end io.write("]")'''
if a.sv in ("zustand", "github") or os.path.isdir(a.sv):   # #160: Buch aus dem Actions-Zustand
    sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as _E
    K = sorted(({"a": x["art"], "t": x["t"], "id": x["id"], "n": x["n"], "b": x["betrag"], "z": x.get("ziel") or 0, "r": x.get("r") or "eigen"}
                for x in _E.zustand_sv(a.sv if os.path.isdir(a.sv) else "zustand")["buch"] if x["art"] in ("kauf", "verk") and x["n"] > 0), key=lambda x: x["t"])
else:
    f = tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False); f.write(LUA); f.close()
    K = sorted(json.loads(subprocess.run(["texlua", f.name, a.sv], capture_output=True, text=True, check=True).stdout), key=lambda x: x["t"])
# Gegenprobe: echter Erlös je Kauf (FIFO aus dem Bilanz-Buch, Verkaufsbetrag nach Gebühr)
from collections import deque
_lose = defaultdict(deque)
for x in K:
    if x["a"] == "kauf":
        x["echt_n"] = 0; x["echt_g"] = 0.0; _lose[x["id"]].append([x["n"], x])
    else:
        vk = x["b"] / x["n"]; n = x["n"]
        while n and _lose[x["id"]]:
            l = _lose[x["id"]][0]; m = min(n, l[0]); kx = l[1]
            kx["echt_n"] += m; kx["echt_g"] += m * (vk + kx["b"] / kx["n"]); l[0] -= m; n -= m
            if l[0] == 0: _lose[x["id"]].popleft()
K = [x for x in K if x["a"] == "kauf"]
jetzt = dt.datetime.now(dt.timezone.utc)
vorher = defaultdict(int); F = []
for x in K:
    x["bekannt"] = vorher[x["id"]] >= 2; vorher[x["id"]] += 1
    if (jetzt - dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)).total_seconds() > 80 * 3600 and x["r"] not in E.VORRAT and x["b"] < 0 \
            and (not a.ab or dt.datetime.fromtimestamp(x["t"], dt.timezone.utc).strftime("%Y-%m-%d") >= a.ab) \
            and (not a.bis or dt.datetime.fromtimestamp(x["t"], dt.timezone.utc).strftime("%Y-%m-%d") < a.bis):
        F.append(x)
ids = {x["id"] for x in F}
R = E.stunden_laden(a.daten, jetzt - dt.timedelta(days=30), ids)
MIN = defaultdict(dict)  # billigstes Angebot je Stunde
for d in sorted(glob.glob(os.path.join(a.daten, "20*.csv"))):
    with open(d, newline="", encoding="utf-8") as fh:
        for z in csv.DictReader(fh):
            if int(z["item_id"]) in ids and z.get("min"):
                MIN[int(z["item_id"])][dt.datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)] = float(z["min"])


def mit(reihe, mn, t0, ek, ziel, s):
    n = 0
    for idx, (t, p25, vn, vpm) in enumerate(reihe):
        h = (t - t0).total_seconds() / 3600
        if h <= 0: continue
        if vn > 0 and vpm and vpm >= ziel:
            n += 1
            if n >= 3: return None  # Ziel zuerst -> wie „ohne“
        if h >= 48: return None
        m = mn.get(t)
        if m and m < ziel and (m - 1) * 0.95 >= ek * (1 + s):
            p = m - 1
            for t2, _, vn2, vpm2 in reihe[idx + 1:]:
                h2 = (t2 - t).total_seconds() / 3600
                if h2 > 8: break
                if vn2 > 0 and vpm2 and vpm2 >= p: return p * 0.95 - ek, "mit", h + h2
    return None


S = {"unbekannt": defaultdict(list), "bekannt": defaultdict(list)}
for x in F:
    ek = -x["b"] / x["n"]; z = x["z"] or ek * 1.15; t0 = dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)
    reihe = R.get(x["id"], [])
    basis = lauf(reihe, t0, ek, z, 48, "üblich")
    if not basis: continue
    g = "bekannt" if x["bekannt"] else "unbekannt"
    S[g]["ohne"].append((basis[0] / ek, basis[0] * x["n"], basis[2]))
    for s in (0.05, 0.10, 0.15, 0.20):
        r = mit(reihe, MIN[x["id"]], t0, ek, z, s) or basis
        S[g][f"+{int(s*100)} %"].append((r[0] / ek, r[0] * x["n"], r[2]))
print(f"Regel-Prüfung mitnehmen – {jetzt:%d.%m. %H:%M} UTC, echte Käufe (ohne Vorrat/Raid, > 80 Std. alt)")
for g, d in S.items():
    if not d: continue
    print(f"\n{g} ({len(d['ohne'])} Käufe)")
    print(f"{'Variante':10s} {'Ø/Fall':>8} {'Median':>8} {'Gold':>9} {'Verlust':>8} {'Ø Std.':>7}")
    for v, L in d.items():
        print(f"{v:10s} {st.mean(q for q,_,_ in L)*100:+7.1f}% {st.median(q for q,_,_ in L)*100:+7.1f}% {sum(b for _,b,_ in L)/10000:+8.1f}g "
              f"{sum(1 for q,_,_ in L if q < 0)/len(L)*100:7.0f}% {st.mean(h for *_,h in L):7.1f}")


# Walk-Forward (Regel 17): Schwelle auf den älteren 2/3 der unbekannten Käufe wählen, auf dem neueren Drittel prüfen
U = [x for x in F if not x["bekannt"] and R.get(x["id"])]
U.sort(key=lambda x: x["t"]); cut = U[len(U) * 2 // 3]["t"] if len(U) >= 30 else None
def summe(L, s):
    g = 0.0
    for x in L:
        ek = -x["b"] / x["n"]; z = x["z"] or ek * 1.15; t0 = dt.datetime.fromtimestamp(x["t"], dt.timezone.utc); reihe = R.get(x["id"], [])
        b = lauf(reihe, t0, ek, z, 48, "üblich")
        if not b: continue
        r = (mit(reihe, MIN[x["id"]], t0, ek, z, s) if s is not None else None) or b
        g += r[0] * x["n"]
    return g / 10000
STUFEN = {"ohne": None, "+5 %": 0.05, "+10 %": 0.10, "+15 %": 0.15, "+20 %": 0.20}
if cut:
    alt = [x for x in U if x["t"] < cut]; neu = [x for x in U if x["t"] >= cut]
    A = {k: summe(alt, v) for k, v in STUFEN.items()}; N = {k: summe(neu, v) for k, v in STUFEN.items()}
    wahl = max(A, key=A.get)
    print(f"\nWalk-Forward: gewählt auf {len(alt)} älteren Käufen (bis {dt.datetime.fromtimestamp(cut, dt.timezone.utc):%d.%m.}): {wahl} "
          f"({A[wahl]:+.1f}g, +5 % {A['+5 %']:+.1f}g) · geprüft auf {len(neu)} neueren: {wahl} {N[wahl]:+.1f}g gegen +5 % {N['+5 %']:+.1f}g, ohne {N['ohne']:+.1f}g")
# Gegenprobe: echte Ergebnisse (verkaufte Stücke) der unbekannten Käufe seit Regel-Start 2.89.1 (30.11.) gegen das Modell „+5 %“
seit = dt.datetime(2026, 11, 30, tzinfo=dt.timezone.utc).timestamp()
G = [x for x in U if x["t"] >= seit and x.get("echt_n", 0) >= x["n"] * 0.8]
if G:
    echt = sum(x["echt_g"] for x in G) / 10000
    mod = summe(G, 0.05)
    print(f"Gegenprobe: {len(G)} unbekannte Käufe seit 30.11. (≥ 80 % verkauft): echt {echt:+.1f}g · Modell +5 % {mod:+.1f}g · Modell ohne {summe(G, None):+.1f}g · Modell +15 % {summe(G, 0.15):+.1f}g")
