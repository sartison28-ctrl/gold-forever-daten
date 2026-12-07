#!/usr/bin/env python3
"""Schlaues System (#150, Alex 06.12.2026 21:07: „alles wird vom schlauen System überwacht, geprüft und mit meiner Abstimmung
angepasst“). Stündlich in der Action, vor der Datendatei. Liest:
  zustand/eigen_buch.json   Bilanz-Buch vom PC (privat, nur Actions-Cache; kommt mit den Scans)
  daten/113/kennzahlen.json, gesundheit.json, basis/regeln.json
Schreibt daten/113/schlau.json (öffentlich: nur Prozente und Zählungen, keine Gold-Beträge) – datendatei.py nimmt es als
GoldForeverData.schlau ins Addon (/gf lernen, Login-Zeile):
  quellen   je Kauf-Quelle 7 Tage + Vorwoche: Käufe, verkaufte Stück, Rendite, Anteil Verlust-Stück, gebundener Anteil
  item      bewährt/vorsicht je Item aus allen echten Geschäften (FIFO): bewährt ≥ 2 Verkaufs-Posten, ≥ 70 % mit Gewinn, Ø > +5 %;
            vorsicht ≥ 2 Posten und < 50 % mit Gewinn
  regeln    Regel-Register mit „fällig“ (letzte Prüfung älter als Abstand) und offenen Vorschlägen
  gesund    Gesamtstatus + Warnungen aus datencheck.py
Ändert keine Regel (Regel 11)."""
import json, os, datetime as dt
from collections import defaultdict, deque
D = os.path.join("daten", "113")
jetzt = dt.datetime.now(dt.timezone.utc); T = jetzt.timestamp()

def lade(p, leer):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception: return leer

buch = lade(os.path.join("zustand", "eigen_buch.json"), [])
K = lade(os.path.join(D, "kennzahlen.json"), {}).get("items", {})
G = lade(os.path.join(D, "gesundheit.json"), {})
R = lade(os.path.join(D, "basis", "regeln.json"), {}).get("regeln", [])
out = {"stand": int(T), "buch_n": len(buch), "buch_bis": max((x["t"] for x in buch), default=0)}

# FIFO: Verkaufs-Posten je Quelle und Item
lager = defaultdict(deque); posten = []
for x in sorted(buch, key=lambda x: x["t"]):
    if x["n"] <= 0: continue
    if x["a"] == "k":
        lager[x["id"]].append([x["n"], -x["b"] / x["n"], x["r"] or "handkauf", x["t"]])
    else:
        je, rest = x["b"] / x["n"], x["n"]
        L = lager[x["id"]]
        while rest > 0 and L:
            p = L[0]; m = min(rest, p[0])
            posten.append({"t": x["t"], "id": x["id"], "q": p[2], "n": m, "ek": p[1] * m, "erl": je * m, "kt": p[3]})
            p[0] -= m; rest -= m
            if p[0] <= 0: L.popleft()
quellen = {}
for name, von, bis in (("woche", T - 7 * 86400, T), ("vorwoche", T - 14 * 86400, T - 7 * 86400)):
    Q = defaultdict(lambda: {"kaeufe": 0, "stk": 0, "ek": 0.0, "erl": 0.0, "verlust": 0})
    for x in buch:
        if x["a"] == "k" and von <= x["t"] < bis: Q[x["r"] or "handkauf"]["kaeufe"] += 1
    for p in posten:
        if von <= p["t"] < bis:
            q = Q[p["q"]]; q["stk"] += p["n"]; q["ek"] += p["ek"]; q["erl"] += p["erl"]
            if p["erl"] < p["ek"]: q["verlust"] += p["n"]
    for q, d in Q.items():
        e = quellen.setdefault(q, {})
        e[name] = {"kaeufe": d["kaeufe"], "stk": d["stk"], "rendite": round((d["erl"] / d["ek"] - 1) * 100, 1) if d["ek"] else None,
                   "verlust": round(d["verlust"] / d["stk"] * 100) if d["stk"] else None}
geb = defaultdict(float); geb_ges = 0.0
for iid, L in lager.items():
    for n, ek, q, t in L:
        geb[q] += n * ek; geb_ges += n * ek
for q in quellen:
    quellen[q]["gebunden"] = round(geb[q] / geb_ges * 100) if geb_ges else 0
out["quellen"] = quellen
# Items
I = defaultdict(list)
for p in posten: I[p["id"]].append(p["erl"] / p["ek"] - 1 if p["ek"] else 0)
item = {}
for iid, r in I.items():
    if len(r) < 2: continue
    ok = sum(1 for x in r if x > 0) / len(r); avg = sum(r) / len(r)
    if ok >= 0.7 and avg > 0.05: item[str(iid)] = {"s": "bewaehrt", "n": len(r), "ok": round(ok * 100), "avg": round(avg * 100, 1)}
    elif ok < 0.5: item[str(iid)] = {"s": "vorsicht", "n": len(r), "ok": round(ok * 100), "avg": round(avg * 100, 1)}
# #192 (Alex 07.12. 20:26): Top-Items nach Gewinn je Gold-Tag (labor/kapital.py, Grenze aus dem Register „kapital“,
# Walk-Forward 07.12.: Top ≥ 100 %/Tag in der Prüfzeit 28,7 % gegen alle 19,2 %, n = 29). Bremser NICHT automatisch
# (nicht prüfbar – nur Warnung im Wächter aus offener Ware).
try:
    import sys as _s2; _s2.path.insert(0, "labor"); import kapital as KP
    _kr = next((x for x in R if x.get("id") == "kapital"), {})
    _top = _kr.get("top_grenze")
    if _top:
        _vb = [{"t": x["t"], "art": "kauf" if x["a"] == "k" else "verk", "id": x["id"], "n": x["n"], "betrag": x["b"], "r": x["r"]} for x in buch]
        # eigener Block (nicht in item: ein Eintrag ohne s würde im Addon den Bilanz-Rückweg von bewaehrtListe abschneiden)
        out["kapital"] = {"top": _top, "item": {str(_iid): {"kl": _k, "rt": round(_rt, 1)}
                          for _iid, (_k, _rt) in KP.klassen(KP.verkaeufe(_vb), _top, None).items()}}
except Exception as _e:
    print("kapital:", _e)
out["item"] = item
# Regeln
regeln = []
for r in R:
    try: alt = (jetzt.date() - dt.date.fromisoformat(r["geprueft"])).days if r.get("geprueft") else 999
    except ValueError: alt = 999
    regeln.append({"id": r["id"], "name": r["name"], "wert": r.get("wert", ""), "geprueft": r.get("geprueft", ""), "alter": alt,
                   "faellig": alt >= r.get("abstand", 7), "ergebnis": r.get("ergebnis", ""),
                   # Regel 17 (Alex 06.12. 22:08): ein Vorschlag erscheint NUR mit Labor, Walk-Forward und Gegenprobe gegen echte Ergebnisse
                   "vorschlag": r.get("vorschlag", "") if (r.get("labor") and r.get("wf") and r.get("gegenprobe")) else "",
                   "ungeprueft": bool(r.get("vorschlag")) and not (r.get("labor") and r.get("wf") and r.get("gegenprobe"))})
    # 3.2.11 (#167): Vorschlag als Datensatz fürs Addon (Ja/Nein-Knöpfe) – nur bei geprüftem Vorschlag (Regel 17)
    if regeln[-1]["vorschlag"]:
        v = r.get("vorschlag_daten") or {}
        regeln[-1].update({k: str(v[k])[:400] for k in ("alt", "neu", "warum", "erwartet", "schwaechen") if v.get(k)})
        regeln[-1]["pruef"] = {"labor": bool(r.get("labor")), "wf": bool(r.get("wf")), "gegenprobe": bool(r.get("gegenprobe"))}
        for k in ("ja", "nein"):
            if r.get(k): regeln[-1][k] = r[k]
out["regeln"] = regeln
# #184 (Alex 07.12. 11:42): Verkauf vs. Markt danach – öffentlich nur Prozente/Zählungen, Gold-Beträge privat in zustand/
try:
    import sys as _sys; _sys.path.insert(0, "labor"); import verkauf_nachher as VN
    _vb = [{"t": x["t"], "art": "kauf" if x["a"] == "k" else "verk", "id": x["id"], "n": x["n"], "betrag": x["b"], "r": x["r"]} for x in buch]
    _F = VN.berechnen(_vb, D, 7, T); _Z = VN.zusammenfassen(_F)
    out["verkauf_nachher"] = {k: {kk: v[kk] for kk in ("verkaeufe", "zu_billig_proz", "liegen_proz", "netto_proz")} for k, v in _Z.items()}
    if os.path.isdir("zustand"):
        json.dump({"stand": int(T), "tage": 7, "zusammen": _Z, "faelle": _F}, open(os.path.join("zustand", "eigen_verkauf_nachher.json"), "w", encoding="utf-8"), ensure_ascii=False)
except Exception as _e:
    print("verkauf_nachher:", _e)
out["gesund"] = {"gesamt": G.get("gesamt", "?"), "warn": [p["name"] + ": " + p["text"] for p in G.get("pruefungen", []) if p.get("stufe") != "ok"]}
json.dump(out, open(os.path.join(D, "schlau.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
f = sum(1 for r in regeln if r["faellig"])
print(f"Schlaues System: Buch {len(buch)} Einträge, {len(quellen)} Quellen, {sum(1 for x in item.values() if x['s']=='bewaehrt')} bewährt / "
      f"{sum(1 for x in item.values() if x['s']=='vorsicht')} Vorsicht, {f} Regel-Prüfungen fällig, Gesundheit {out['gesund']['gesamt']}")
