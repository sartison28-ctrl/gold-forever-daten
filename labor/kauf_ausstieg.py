"""#148: Ausstiegs-Frist je Quelle an ECHTEN Käufen (Bilanz-Buch: echter EK, Ziel aus dem Kauf) statt an Vorschlägen
(Dip/Standard/Reset loggen beim Vorschlag kein Ziel/keinen Marktpreis). Halten bis Ziel (>= 3 Stunden Verkäufe >= Ziel), sonst nach
Frist F zum üblichen Preis (wie #144). Raid/Vorrat ausgenommen (eigener Termin).  Aufruf: python3 labor/kauf_ausstieg.py <SV>"""
import json, os, subprocess, sys, tempfile, datetime as dt, statistics as st
from collections import defaultdict
sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as E
ns = {"__file__": os.path.join(os.path.dirname(__file__), "prognose_ausstieg.py")}
exec(open(ns["__file__"], encoding="utf-8").read().split("ap = argparse")[0], ns); lauf = ns["lauf"]
LUA = r'''dofile(arg[1]); io.write("[") local k=0
for _, x in ipairs(((GoldForeverDB.bilanz or {}).buch) or {}) do if x.art=="kauf" and x.id and (x.n or 0)>0 then k=k+1
io.write((k>1 and "," or "")..string.format('{"t":%d,"id":%d,"n":%d,"b":%d,"z":%d,"r":"%s"}',x.t,x.id,x.n,x.betrag or 0,x.ziel or 0,tostring(x.r or (x.v and "vorschlag") or "eigen"))) end end io.write("]")'''
if sys.argv[1] in ("zustand", "github") or os.path.isdir(sys.argv[1]):   # #160: Buch aus dem Actions-Zustand
    K = [{"t": x["t"], "id": x["id"], "n": x["n"], "b": x["betrag"], "z": x.get("ziel") or 0, "r": x.get("r") or "handkauf"}
         for x in E.zustand_sv(sys.argv[1] if os.path.isdir(sys.argv[1]) else "zustand")["buch"] if x["art"] == "kauf" and x["n"] > 0]
else:
    f = tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False); f.write(LUA); f.close()
    K = json.loads(subprocess.run(["texlua", f.name, sys.argv[1]], capture_output=True, text=True, check=True).stdout)
jetzt = dt.datetime.now(dt.timezone.utc)
K = [x for x in K if (jetzt - dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)).total_seconds() > 80 * 3600 and x["r"] not in E.VORRAT]
R = E.stunden_laden(os.path.join(os.path.dirname(__file__), "..", "daten", "113"), jetzt - dt.timedelta(days=30), {x["id"] for x in K})
G = defaultdict(lambda: defaultdict(list))
for x in K:
    ek = -x["b"] / x["n"]; z = x["z"] or ek * 1.15; t0 = dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)
    if ek <= 0: continue
    for fr in (12, 24, 48, 72):
        r = lauf(R.get(x["id"], []), t0, ek, z, fr, "üblich")
        if r: G[x["r"]][fr].append((max(-1, min(1, r[0] / ek)), r[0] * x["n"], r[1] == "ziel"))
print(f"{'Quelle':12s} {'Käufe':>5}  " + "  ".join(f"{fr:>2}h: Ø/Fall  Gold   Ziel" for fr in (12, 24, 48, 72)))
for q, d in sorted(G.items(), key=lambda kv: -len(kv[1][12])):
    if len(d[72]) < 5: continue
    print(f"{q:12s} {len(d[72]):5d}  " + "  ".join(f"{st.mean(a for a,_,_ in d[fr])*100:+7.1f}% {sum(b for _,b,_ in d[fr])/10000:+6.1f}g {sum(c for *_,c in d[fr])/len(d[fr])*100:4.0f}%" for fr in (12, 24, 48, 72)))
