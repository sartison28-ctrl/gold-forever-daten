"""#148 Komplett-Prüfung (Alex 06.12. 20:27): echte Ergebnisse je Kauf-Quelle aus dem Bilanz-Buch (FIFO je Item).
Käufe tragen r (Quelle) und v (nach Vorschlag). Verkäufe: betrag = Erlös nach Gebühr. Offener Rest bewertet zum 7-Tage-VK (vp) × 0,95.
Aufruf: python3 labor/bilanz_quelle.py <GoldForever.lua>"""
import json, os, subprocess, sys, tempfile, datetime as dt
from collections import defaultdict, deque
LUA = r'''
dofile(arg[1])
local function e(v) if type(v)=="number" then return string.format("%.0f",v) elseif type(v)=="boolean" then return tostring(v) else return '"'..tostring(v):gsub('"','')..'"' end end
io.write("[")
for k, x in ipairs(((GoldForeverDB.bilanz or {}).buch) or {}) do
  local s = {}
  for _, f in ipairs({"t","art","id","n","betrag","r","v","char","ziel","ek"}) do if x[f] ~= nil then s[#s+1] = '"'..f..'":'..e(x[f]) end end
  io.write((k>1 and "," or "").."{"..table.concat(s,",").."}")
end
io.write("]")
'''
def auswerten(sv):
    if sv in ("zustand", "github") or os.path.isdir(sv):   # #160: Buch aus dem Actions-Zustand
        sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as _E
        sv_json = [{"t": x["t"], "art": x["art"], "id": x["id"], "n": x["n"], "betrag": x["betrag"], "r": x.get("r") if x.get("r") not in ("vorschlag", "handkauf") else None,
                    "v": x.get("r") == "vorschlag"} for x in _E.zustand_sv(sv if os.path.isdir(sv) else "zustand")["buch"]]
        return _auswerten_buch(sv_json)
    f = tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False); f.write(LUA); f.close()
    buch = json.loads(subprocess.run(["texlua", f.name, sv], capture_output=True, text=True, check=True).stdout)
    return _auswerten_buch(buch)


def _auswerten_buch(buch):
    K = json.load(open(os.path.join(os.path.dirname(__file__), "..", "daten", "113", "kennzahlen.json")))["items"]
    arten = defaultdict(int)
    for x in buch: arten[x.get("art")] += 1
    print("Buch-Einträge:", dict(arten), "von", dt.datetime.fromtimestamp(min(x["t"] for x in buch)).strftime("%d.%m."), "bis", dt.datetime.fromtimestamp(max(x["t"] for x in buch)).strftime("%d.%m. %H:%M"))
    lager = defaultdict(deque)   # id -> [n, ek_je, quelle, t]
    Q = defaultdict(lambda: {"kauf": 0, "einsatz": 0, "erloes": 0, "ek_verk": 0, "n_verk": 0, "rest_n": 0, "rest_ek": 0, "rest_wert": 0, "verlust_n": 0, "items": set(), "dauer": []})
    ohne = {"n": 0, "erloes": 0}
    for x in sorted(buch, key=lambda x: x["t"]):
        n = x.get("n") or 0
        if n <= 0: continue
        if x["art"] == "kauf":
            q = x.get("r") or ("vorschlag" if x.get("v") else "handkauf")
            lager[x["id"]].append([n, -x["betrag"] / n, q, x["t"]])
            Q[q]["kauf"] += 1; Q[q]["einsatz"] += -x["betrag"]; Q[q]["items"].add(x["id"])
        elif x["art"] == "verk":
            je = x["betrag"] / n; rest = n; L = lager[x["id"]]
            while rest > 0 and L:
                pos = L[0]; m = min(rest, pos[0]); q = Q[pos[2]]
                q["erloes"] += je * m; q["ek_verk"] += pos[1] * m; q["n_verk"] += m
                q["dauer"].append((x["t"] - pos[3]) / 3600)
                if je < pos[1]: q["verlust_n"] += m
                pos[0] -= m; rest -= m
                if pos[0] <= 0: L.popleft()
            if rest > 0: ohne["n"] += rest; ohne["erloes"] += je * rest
    for iid, L in lager.items():
        vp = (K.get(str(iid)) or {}).get("vp") or 0
        for n, ek, q, t in L:
            Q[q]["rest_n"] += n; Q[q]["rest_ek"] += ek * n; Q[q]["rest_wert"] += vp * 0.95 * n
    g = lambda c: f"{c/10000:+.1f}g"
    print(f"\n{'Quelle':16s} {'Käufe':>5} {'Einsatz':>9} {'verk. Stk':>9} {'Gewinn verk.':>12} {'Rendite':>8} {'Verlust-Stk':>11} {'Ø Std.':>6} {'Rest EK':>8} {'Rest zu vp':>10}")
    tot = [0, 0, 0]
    for q, d in sorted(Q.items(), key=lambda kv: -kv[1]["einsatz"]):
        gew = d["erloes"] - d["ek_verk"]; tot[0] += gew; tot[1] += d["rest_wert"] - d["rest_ek"]
        ren = gew / d["ek_verk"] * 100 if d["ek_verk"] else 0
        dau = sorted(d["dauer"])[len(d["dauer"]) // 2] if d["dauer"] else 0
        print(f"{q:16s} {d['kauf']:5d} {d['einsatz']/10000:8.1f}g {d['n_verk']:9d} {g(gew):>12} {ren:+7.1f}% {d['verlust_n']/max(1,d['n_verk'])*100:10.0f}% {dau:6.0f} {d['rest_ek']/10000:7.1f}g {g(d['rest_wert']-d['rest_ek']):>10}")
    print(f"\nSumme Gewinn verkauft {g(tot[0])} · offener Rest zu vp {g(tot[1])} · Verkäufe ohne passenden Kauf (Loot/vor Buchbeginn): {ohne['n']} Stk., {ohne['erloes']/10000:.1f}g")


if __name__ == "__main__":
    auswerten(sys.argv[1])
