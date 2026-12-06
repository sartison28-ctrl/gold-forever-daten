"""Ergebnis-Check L10 (Wächter) – seit 02.12.2026 als Skript (#84 V2, Ja Alex 19:53).

Jeder Vorschlag (GoldForeverDB.aktionen a="vorschl") wird gegen die Stunden-CSV daten/113/<Tag>.csv geprüft:
  Ziel      – nach dem Vorschlag zahlten Käufer ≥ Ziel (verkauf_preis_median ≥ z bei Verkäufen)
  Markt fiel – p25 in ≥ 4 Messungen hintereinander unter Einkauf + 5 %, frühestens 12 Std. nach dem Vorschlag,
              UND bis zur Frist kein Ziel mehr (V2, Alex 05.12. 18:20 „Ja“ zum Wächter-Vorschlag) – vorher „läuft“
  Ziel spät – erst „fiel“, danach bis zur Frist doch Ziel mit echtem Absatz (>= 3 Stunden mit Verkäufen zum Ziel; Treffer)
  Zeitlimit – nichts davon innerhalb der Frist
  läuft     – Frist noch nicht vorbei

Unterschiede zur Handrechnung im Wächter-Bericht 02.12.:
  * Einkauf = Marktpreis beim Vorschlag (Feld m, seit 2.98). Fehlt m (ältere Vorschläge), nimmt das Skript bei
    Prognose/Dip den p25 der Stunde des Vorschlags – p ist dort die Kauf-GRENZE, nicht der Preis (Wächter-Korrektur V1).
  * V2: Raid-/Vorrat-Ware (raid, raid-zutat, raid-vorrat, dunkelmond, event, investment, invest) wird bis zum
    Raid-Termin gemessen (Frist = Raidstart + 1 Tag, 23:59 Ortszeit) statt 72 Std. „Markt fiel“ zählt dort erst nach der
    Frist nicht mehr als Fehlschlag – zwischendurch fallende Preise sind beim Halten bis zum Raid eingeplant.
  * Gekauft = Buch-Eintrag kauf ≤ 3 Std. nach dem Vorschlag; Ergebnis = Verkäufe danach (FIFO, grob).

Aufruf: python3 labor/ergebnis.py <GoldForever.lua> [--stunden 72] [--raid 2026-12-09] [--json aus.json]
"""
import argparse, csv, datetime as dt, glob, json, os, subprocess, sys, tempfile
from collections import defaultdict

VORRAT = {"raid", "raid-zutat", "raid-vorrat", "dunkelmond", "event", "investment", "invest", "invest-trend"}
BERLIN = dt.timezone(dt.timedelta(hours=1))   # Dezember: MEZ

LUA_DUMP = r'''
dofile(arg[1])
local function esc(s) return (tostring(s):gsub('\\', '\\\\'):gsub('"', '\\"')) end
local out = {}
local function feld(k, v)
  if v == nil then return nil end
  if type(v) == "number" then return '"' .. k .. '":' .. string.format("%.0f", v) end
  return '"' .. k .. '":"' .. esc(v) .. '"'
end
local function obj(t, keys)
  local s = {}
  for _, k in ipairs(keys) do local f = feld(k, t[k]); if f then s[#s + 1] = f end end
  return "{" .. table.concat(s, ",") .. "}"
end
io.write('{"aktionen":[')
local erst = true
for _, a in ipairs(GoldForeverDB.aktionen or {}) do
  if a.a == "vorschl" or a.a == "kauf" then
    io.write((erst and "" or ","), obj(a, { "t", "a", "id", "n", "p", "r", "z", "m" })); erst = false
  end
end
io.write('],"buch":[')
erst = true
for _, x in ipairs(((GoldForeverDB.bilanz or {}).buch) or {}) do
  if x.art == "kauf" or x.art == "verk" then io.write((erst and "" or ","), obj(x, { "t", "art", "id", "n", "betrag", "char", "r" })); erst = false end
end
io.write(']}')
'''


def zustand_sv(ordner="zustand"):
    """#160: Bilanz-Buch + Vorschläge vom PC (Actions-Zustand) im Format von sv_lesen – Labore laufen damit ohne Spielstand."""
    buch = json.load(open(os.path.join(ordner, "eigen_buch.json"), encoding="utf-8")) if os.path.exists(os.path.join(ordner, "eigen_buch.json")) else []
    vor = json.load(open(os.path.join(ordner, "eigen_vorschl.json"), encoding="utf-8")) if os.path.exists(os.path.join(ordner, "eigen_vorschl.json")) else []
    return {"aktionen": [{"t": x["t"], "a": "vorschl", "id": x["id"], "n": x["n"], "p": x["p"], "r": x["r"], "z": x.get("z"), "m": x.get("m")} for x in vor],
            "buch": [{"t": x["t"], "art": "kauf" if x["a"] == "k" else "verk", "id": x["id"], "n": x["n"], "betrag": x["b"], "r": x["r"], "ziel": x.get("z") or None} for x in buch]}


def sv_lesen(pfad):
    if pfad in ("zustand", "github") or os.path.isdir(pfad):
        return zustand_sv(pfad if os.path.isdir(pfad) else "zustand")
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as f:
        f.write(LUA_DUMP)
        skript = f.name
    try:
        roh = subprocess.run(["texlua", skript, pfad], capture_output=True, text=True, check=True).stdout
    finally:
        os.unlink(skript)
    return json.loads(roh)


def zahl(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def stunden_laden(ordner, ab, ids):
    """je Item: Liste (zeit, p25, verkauf_n, verkauf_preis_median), zeitlich sortiert"""
    R = defaultdict(list)
    tag0 = (ab - dt.timedelta(days=1)).date()
    for d in sorted(glob.glob(os.path.join(ordner, "20*.csv"))):
        try:
            tag = dt.date.fromisoformat(os.path.basename(d)[:10])
        except ValueError:
            continue
        if tag < tag0:
            continue
        with open(d, newline="", encoding="utf-8") as f:
            for z in csv.DictReader(f):
                iid = int(z["item_id"])
                if iid not in ids:
                    continue
                t = dt.datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
                R[iid].append((t, zahl(z.get("p25")), zahl(z.get("verkauf_schaetzung")) or 0, zahl(z.get("verkauf_preis_median"))))
    for v in R.values():
        v.sort(key=lambda x: x[0])
    return R


def pruefen(v, reihe, jetzt, raid_frist, stunden):
    t0 = dt.datetime.fromtimestamp(v["t"], dt.timezone.utc)
    r = v.get("r") or "?"
    vorrat = r in VORRAT
    frist = raid_frist if vorrat else t0 + dt.timedelta(hours=stunden)
    # Einkauf: Marktpreis m (seit 2.98); sonst bei Prognose/Dip p25 der Vorschlags-Stunde, sonst p
    ek = v.get("m")
    quelle_ek = "m"
    if not ek:
        if r in ("prognose", "dip"):
            nah = [x for x in reihe if abs((x[0] - t0).total_seconds()) <= 2 * 3600 and x[1]]
            ek = min(nah, key=lambda x: abs((x[0] - t0).total_seconds()))[1] if nah else v.get("p")
            quelle_ek = "p25"
        else:
            ek, quelle_ek = v.get("p"), "p"
    ziel = v.get("z") or (ek * 1.10 if ek else None)
    if not ek or not ziel:
        return None
    unter, fiel_t, spaet_n = 0, None, 0
    for t, p25, vn, vpm in reihe:
        if t <= t0 or t > frist:
            continue
        if vn > 0 and vpm and vpm >= ziel:
            if not fiel_t:
                return dict(stand="ziel", wann=t, ek=ek, ek_q=quelle_ek, ziel=ziel, vorrat=vorrat, frist=frist)
            # nach „fiel“ braucht es echten Absatz: >= 3 Stunden mit Verkäufen zum Ziel (Einzelausreißer zählen nicht)
            spaet_n += 1
            if spaet_n >= 3:
                return dict(stand="spaet", wann=t, fiel_t=fiel_t, ek=ek, ek_q=quelle_ek, ziel=ziel, vorrat=vorrat, frist=frist)
            continue
        if not vorrat and not fiel_t and p25 and p25 < ek * 1.05 and (t - t0).total_seconds() >= 12 * 3600:
            unter += 1
            if unter >= 4:
                fiel_t = t   # V2: erst merken – „fiel“ nur, wenn bis zur Frist kein Ziel mehr kommt
        else:
            unter = 0
    if fiel_t:
        stand = "fiel" if jetzt > frist else "laeuft"
        return dict(stand=stand, wann=fiel_t, fiel_t=fiel_t, ek=ek, ek_q=quelle_ek, ziel=ziel, vorrat=vorrat, frist=frist)
    stand = "zeit" if jetzt > frist else "laeuft"
    return dict(stand=stand, wann=None, ek=ek, ek_q=quelle_ek, ziel=ziel, vorrat=vorrat, frist=frist)


def kaeufe_und_ergebnis(vor, buch):
    """gekauft ≤ 3 Std. nach dem Vorschlag; Ergebnis der Verkäufe danach (FIFO grob über alle Chars)"""
    kauf = [x for x in buch if x["art"] == "kauf" and x.get("id") == vor["id"] and 0 <= x["t"] - vor["t"] <= 3 * 3600]
    if not kauf:
        return None
    n = sum(x.get("n", 0) for x in kauf)
    ek = -sum(x.get("betrag", 0) for x in kauf)
    t1 = min(x["t"] for x in kauf)
    verk = [x for x in buch if x["art"] == "verk" and x.get("id") == vor["id"] and x["t"] > t1]
    vn, erl = 0, 0
    for x in sorted(verk, key=lambda x: x["t"]):
        m = min(x.get("n", 0), n - vn)
        if m <= 0:
            break
        erl += x.get("betrag", 0) * m / max(1, x.get("n", 1))
        vn += m
    gewinn = erl - ek * vn / max(1, n)
    return dict(n=n, ek=ek, verkauft=vn, gewinn=gewinn)


def geld(c):
    c = int(round(c))
    s = "-" if c < 0 else ""
    c = abs(c)
    g, si, k = c // 10000, (c // 100) % 100, c % 100
    teile = ([f"{g}g"] if g else []) + ([f"{si}s"] if si else []) + [f"{k}c"]
    return s + " ".join(teile)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sv")
    ap.add_argument("--daten", default="daten/113")
    ap.add_argument("--stunden", type=int, default=72)
    ap.add_argument("--raid", default="2026-12-09")
    ap.add_argument("--json")
    a = ap.parse_args()
    S = sv_lesen(a.sv)
    jetzt = dt.datetime.now(dt.timezone.utc)
    raid = dt.date.fromisoformat(a.raid)
    raid_frist = dt.datetime.combine(raid + dt.timedelta(days=1), dt.time(23, 59), BERLIN).astimezone(dt.timezone.utc)
    ab = jetzt - dt.timedelta(hours=a.stunden)
    # je Item und Quelle höchstens ein Vorschlag je 24 Std.; Vorrat-Ware: alle seit dem 25.11. (Kauffenster vor dem Raid)
    ab_vorrat = min(ab, dt.datetime.combine(raid - dt.timedelta(days=14), dt.time(0), BERLIN).astimezone(dt.timezone.utc))
    vor, letzt = [], {}
    for x in sorted((x for x in S["aktionen"] if x["a"] == "vorschl" and x.get("id")), key=lambda x: x["t"]):
        r = x.get("r") or "?"
        t = dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)
        if t < (ab_vorrat if r in VORRAT else ab):
            continue
        k = (r, x["id"])
        if k in letzt and x["t"] - letzt[k] < 24 * 3600:
            continue
        letzt[k] = x["t"]
        vor.append(x)
    R = stunden_laden(a.daten, ab_vorrat, {x["id"] for x in vor})
    tab = defaultdict(lambda: defaultdict(int))
    kauf = defaultdict(lambda: dict(n=0, kaeufe=0, verkauft=0, gewinn=0.0))
    zeilen = []
    for v in vor:
        e = pruefen(v, R.get(v["id"], []), jetzt, raid_frist, a.stunden)
        if not e:
            continue
        r = v.get("r") or "?"
        tab[r]["vorschlaege"] += 1
        tab[r][e["stand"]] += 1
        k = kaeufe_und_ergebnis(v, S["buch"])
        if k:
            K = kauf[r]
            K["kaeufe"] += 1; K["n"] += k["n"]; K["verkauft"] += k["verkauft"]; K["gewinn"] += k["gewinn"]
        zeilen.append(dict(id=v["id"], r=r, t=v["t"], stand=e["stand"], ek=e["ek"], ek_quelle=e["ek_q"], ziel=e["ziel"],
                           vorrat=e["vorrat"], frist=e["frist"].isoformat(), gekauft=k))
    print(f"Ergebnis-Check {jetzt.astimezone(BERLIN):%d.%m. %H:%M} – Vorschläge {a.stunden} Std. (Raid/Vorrat bis {raid_frist.astimezone(BERLIN):%d.%m. %H:%M})")
    # #148 E (Alex 06.12. 20:45): „Quote“ entfernt – „Ziel“ ist schon erreicht, wenn der Markt einmal den üblichen Preis zahlt
    # (06.12.: 100 % in allen Quellen, auch mit 3 Stunden). Maßstab ist der echte Gewinn je Quelle (Bilanz-Buch, unten).
    print(f"{'Quelle':12} {'Vorschl.':>8} {'Ziel':>5} {'spät':>5} {'fiel':>5} {'Zeit':>5} {'läuft':>6} | gekauft · verkauft · Gewinn")
    for r in sorted(tab, key=lambda r: -tab[r]["vorschlaege"]):
        T = tab[r]
        K = kauf.get(r)
        ktxt = f"{K['kaeufe']} ({K['n']} Stk) · {K['verkauft']} · {geld(K['gewinn'])}" if K else "–"
        print(f"{r:12} {T['vorschlaege']:>8} {T['ziel']:>5} {T['spaet']:>5} {T['fiel']:>5} {T['zeit']:>5} {T['laeuft']:>6} | {ktxt}")
    print("\nEchter Gewinn je Quelle (Bilanz-Buch, FIFO, nach Gebühr) – Maßstab für Wächter und Wochenanalyse:")
    try:
        sys.path.insert(0, os.path.dirname(__file__)); import bilanz_quelle; bilanz_quelle.auswerten(a.sv)
    except Exception as e:
        print("  (Bilanz nicht lesbar:", e, ")")
    if a.json:
        json.dump(dict(stand=jetzt.isoformat(), tabelle={r: dict(T) for r, T in tab.items()}, kaeufe=kauf, vorschlaege=zeilen),
                  open(a.json, "w"), ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
