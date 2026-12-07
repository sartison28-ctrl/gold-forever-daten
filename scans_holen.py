"""#86 (Alex 02.12. 22:05): eigene Scans aus dem Spiel (Vollscan + Sniper-Stunden) ins Daten-Repo holen.

Weg: Addon legt beim Ausloggen/Reload die Scans der letzten 26 Std. bereit (GoldForeverDB.scanExport) → PC-Aufgabe lädt
neue als Datei-Anhang an ntfy-Thema <NTFY_TOPIC>-scan hoch (Anhänge 3 Std. abrufbar) → dieser Schritt (stündlich in der
GitHub-Action) holt sie und schreibt
  daten/113/scans/voll_<Tag>.csv    zeit_utc, item_id, min, stueck, auktionen, stueck_bis_5pct
  daten/113/scans/sniper_<Tag>.csv  zeit_utc, item_id, min, max, stueck_min, stueck_max, sichtungen
Ohne Secret NTFY_TOPIC: nichts. Auch direkt aus einer SV-Datei: python3 scans_holen.py --sv GoldForever.lua (Nachtrag).
"""
import csv, datetime as dt, json, os, re, subprocess, sys, tempfile, urllib.request
from collections import defaultdict

ORDNER = os.path.join("daten", "113")
ZIEL = os.path.join(ORDNER, "scans")
ZUSTAND = os.path.join("zustand", "scans_geholt.json")
KOPF = {"V": ["zeit_utc", "item_id", "min", "stueck", "auktionen", "stueck_bis_5pct"],
        "N": ["zeit_utc", "item_id", "min", "max", "stueck_min", "stueck_max", "sichtungen"]}
DATEI = {"V": "voll_{}.csv", "N": "sniper_{}.csv"}


def zerlegen(text):
    """'V|t|auk|id:m:q:a:q5;…' bzw. 'N|t|0|id:min:max:qmin:qmax:n;…' -> (art, t, zeilen)"""
    teile = text.strip().split("|", 3)
    if len(teile) < 4 or teile[0] not in ("V", "N") or not teile[1].isdigit():
        return None
    art, t = teile[0], int(teile[1])
    zeit = dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    zeilen = []
    for e in teile[3].split(";"):
        f = e.split(":")
        if not f or not f[0].isdigit():
            continue
        werte = f[1:6] if art == "N" else f[1:5]
        zeilen.append([zeit, f[0]] + [w if re.fullmatch(r"\d+", w or "") else "" for w in werte])
    return art, t, zeilen


def schreiben(art, t, zeilen, schon):
    key = f"{art}{t}"
    if key in schon or not zeilen:
        return 0
    tag = dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d")
    os.makedirs(ZIEL, exist_ok=True)
    pfad = os.path.join(ZIEL, DATEI[art].format(tag))
    neu = not os.path.exists(pfad)
    if not neu and zeilen[0][0] + "," in open(pfad, encoding="utf-8").read():  # schon drin (z. B. Zustand-Cache verloren)
        schon[key] = int(dt.datetime.now(dt.timezone.utc).timestamp())
        return 0
    with open(pfad, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if neu:
            w.writerow(KOPF[art])
        w.writerows(zeilen)
    schon[key] = int(dt.datetime.now(dt.timezone.utc).timestamp())
    return len(zeilen)


BUCH = os.path.join("zustand", "eigen_buch.json")   # privat: nur im Actions-Cache, nie im (öffentlichen) Git


def buch_merken(text):
    """3.2.0 (#150 Schlaues System): „B|zeit|n|t:k/v:id:n:betrag:r:ziel;…“ -> zustand/eigen_buch.json (zusammengeführt, ohne Doppeltes)"""
    teile = text.strip().split("|", 3)
    if len(teile) < 4 or teile[0] != "B":
        return 0
    alt = json.load(open(BUCH, encoding="utf-8")) if os.path.exists(BUCH) else []
    da = {(x["t"], x["a"], x["id"], x["n"], x["b"]) for x in alt}
    neu = 0
    for e in teile[3].split(";"):
        f = e.split(":")
        if len(f) < 7 or not f[0].isdigit():
            continue
        try:
            x = {"t": int(f[0]), "a": f[1], "id": int(f[2]), "n": int(f[3]), "b": int(f[4]), "r": f[5], "z": int(f[6] or 0)}
        except ValueError:
            continue
        k = (x["t"], x["a"], x["id"], x["n"], x["b"])
        if k not in da:
            da.add(k); alt.append(x); neu += 1
    alt.sort(key=lambda x: x["t"])
    os.makedirs(os.path.dirname(BUCH), exist_ok=True)
    json.dump(alt, open(BUCH, "w", encoding="utf-8"))
    return neu


def suchen_merken(text):
    """3.2.1 (#153, Regel 13): Einzelsuchen „S|zeit|n|t:id:p:q:q5;…“ -> daten/113/scans/suche_<Tag>.csv"""
    teile = text.strip().split("|", 3)
    if len(teile) < 4 or teile[0] != "S":
        return 0
    rows = defaultdict(list)
    for e in teile[3].split(";"):
        f = e.split(":")
        if len(f) < 5 or not f[0].isdigit():
            continue
        t = dt.datetime.fromtimestamp(int(f[0]), dt.timezone.utc)
        rows[t.strftime("%Y-%m-%d")].append([t.strftime("%Y-%m-%dT%H:%MZ"), f[1], f[2], f[3], f[4]])
    n = 0
    for tag, zz in rows.items():
        pfad = os.path.join(ZIEL, f"suche_{tag}.csv"); os.makedirs(ZIEL, exist_ok=True)
        da = set(open(pfad, encoding="utf-8").read().splitlines()) if os.path.exists(pfad) else set()
        with open(pfad, "a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if not da:
                w.writerow(["zeit_utc", "item_id", "min", "stueck", "stueck_bis_5pct"])
            for z in zz:
                if ",".join(z) not in da:
                    w.writerow(z); n += 1
    return n


def fehler_merken(text):
    """3.2.1 (#152, Regel 14): GF-Lua-Fehler „F|zeit|n|t~n~version~wo~meldung~stack;…“ -> daten/113/fehler.json (Wächter liest es)"""
    teile = text.strip().split("|", 3)
    if len(teile) < 4 or teile[0] != "F":
        return 0
    pfad = os.path.join(ORDNER, "fehler.json")
    alt = json.load(open(pfad, encoding="utf-8")) if os.path.exists(pfad) else {"fehler": []}
    da = {x["m"]: x for x in alt["fehler"]}
    for e in teile[3].split(";"):
        f = e.split("~")
        if len(f) < 5:
            continue
        x = {"t": int(f[0] or 0), "n": int(f[1] or 1), "v": f[2], "wo": f[3], "m": f[4], "s": f[5] if len(f) > 5 else ""}
        if x["m"] in da:
            da[x["m"]].update(t=max(x["t"], da[x["m"]]["t"]), n=max(x["n"], da[x["m"]]["n"]), v=x["v"])
        else:
            da[x["m"]] = x
    alt["fehler"] = sorted(da.values(), key=lambda x: -x["t"])[:40]
    alt["stand"] = int(dt.datetime.now(dt.timezone.utc).timestamp())
    json.dump(alt, open(pfad, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return len(alt["fehler"])


def ja_merken(text):
    """3.2.1 (#154): Alex' Ja im Spiel (/gf ja) „J|zeit|n|regel_id:t;…“ -> daten/113/basis/regeln.json Feld ja (LOGIK baut danach)"""
    teile = text.strip().split("|", 3)
    if len(teile) < 4 or teile[0] != "J":
        return 0
    pfad = os.path.join(ORDNER, "basis", "regeln.json")
    d = json.load(open(pfad, encoding="utf-8"))
    ja, nein = {}, {}
    for e in teile[3].split(";"):
        f = e.split(":")
        if len(f) >= 2 and f[1].isdigit():
            zeit = dt.datetime.fromtimestamp(int(f[1]), dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            # 3.2.11 (#167): Nein aus dem Addon kommt als „id:zeit:n“
            (nein if len(f) >= 3 and f[2] == "n" else ja)[f[0]] = zeit
    n = 0
    for r in d.get("regeln", []):
        if r["id"] in ja and r.get("vorschlag") and r.get("ja") != ja[r["id"]]:
            r["ja"] = ja[r["id"]]; r.pop("nein", None); n += 1
        if r["id"] in nein and r.get("vorschlag") and r.get("nein") != nein[r["id"]] and not r.get("ja"):
            r["nein"] = nein[r["id"]]; n += 1
    if n:
        json.dump(d, open(pfad, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return n


def vorschl_merken(text):
    """3.2.6 (#160): Vorschläge „A|zeit|n|t:id:n:p:r:z:m;…“ -> zustand/eigen_vorschl.json (privat, nur Actions-Cache)"""
    teile = text.strip().split("|", 3)
    if len(teile) < 4 or teile[0] != "A":
        return 0
    pfad = os.path.join("zustand", "eigen_vorschl.json")
    alt = json.load(open(pfad, encoding="utf-8")) if os.path.exists(pfad) else []
    da = {(x["t"], x["id"], x["r"]) for x in alt}
    n = 0
    for e in teile[3].split(";"):
        f = e.split(":")
        if len(f) < 7 or not f[0].isdigit():
            continue
        try:
            x = {"t": int(f[0]), "id": int(f[1]), "n": int(f[2] or 0), "p": int(f[3] or 0), "r": f[4], "z": int(f[5] or 0) or None, "m": int(f[6] or 0) or None}
        except ValueError:
            continue
        if (x["t"], x["id"], x["r"]) not in da:
            da.add((x["t"], x["id"], x["r"])); alt.append(x); n += 1
    alt.sort(key=lambda x: x["t"])
    os.makedirs("zustand", exist_ok=True)
    json.dump(alt, open(pfad, "w", encoding="utf-8"))
    return n


ROH_ZIEL = {"W": "eigen_bestand", "E": "eigen_angebote", "K": "eigen_sniperlog", "Z": "eigen_sniperdiag", "M": "eigen_vermoegen"}


def roh_merken(text):
    """3.2.7 (#163, Alex 07.12. „das soll alles rein gehen“): W Bestand, E eigene Angebote, K Sniper-Protokoll,
    Z Sniper-Diagnose, M Vermögen -> zustand/<name>.json (privat, nur Actions-Cache). Je Export ein Schnappschuss
    {t, zeilen}; Zeilen, die schon im letzten Schnappschuss stehen (K, M = Verläufe), werden nicht doppelt gespeichert."""
    teile = text.strip().split("|", 3)
    if len(teile) < 4 or teile[0] not in ROH_ZIEL or not teile[1].isdigit():
        return 0
    art, t = teile[0], int(teile[1])
    pfad = os.path.join("zustand", ROH_ZIEL[art] + ".json")
    alt = json.load(open(pfad, encoding="utf-8")) if os.path.exists(pfad) else []
    if any(x["t"] == t for x in alt):
        return 0
    zeilen = [z for z in teile[3].split(";") if z]
    if art in "KM":   # Verläufe: nur neue Zeilen
        da = {z for x in alt for z in x["zeilen"]}
        zeilen = [z for z in zeilen if z not in da]
    alt.append({"t": t, "zeilen": zeilen})
    grenze = t - 60 * 86400
    alt = [x for x in alt if x["t"] >= grenze]
    alt.sort(key=lambda x: x["t"])
    os.makedirs("zustand", exist_ok=True)
    json.dump(alt, open(pfad, "w", encoding="utf-8"), ensure_ascii=False)
    return len(zeilen) or 1


def leiter_merken(text):
    """3.2.7 (#163/#158): volle Preisleiter eigener Suchen „L|zeit|n|t:id:p,q/p,q/…;…“ -> daten/113/scans/leiter_<Tag>.csv"""
    teile = text.strip().split("|", 3)
    if len(teile) < 4 or teile[0] != "L":
        return 0
    n = 0
    neu = {}
    for e in teile[3].split(";"):
        f = e.split(":")
        if len(f) < 3 or not f[0].isdigit() or not f[1].isdigit():
            continue
        tag = dt.datetime.fromtimestamp(int(f[0]), dt.timezone.utc).strftime("%Y-%m-%d")
        neu.setdefault(tag, []).append((int(f[0]), int(f[1]), f[2]))
    for tag, zeilen in neu.items():
        pfad = os.path.join(ZIEL, f"leiter_{tag}.csv"); os.makedirs(ZIEL, exist_ok=True)
        da = set()
        if os.path.exists(pfad):
            for z in open(pfad, encoding="utf-8").read().splitlines()[1:]:
                a = z.split(",", 2)
                if len(a) >= 2:
                    da.add((a[0], a[1]))
        neu_datei = not os.path.exists(pfad)
        with open(pfad, "a", encoding="utf-8") as f:
            if neu_datei:
                f.write("t,id,stufen_p_q\n")
            for t, i, st in zeilen:
                if (str(t), str(i)) in da:
                    continue
                f.write(f"{t},{i},{st}\n"); da.add((str(t), str(i))); n += 1
    return n


EXTRA = {"B": lambda t: buch_merken(t), "S": suchen_merken, "F": fehler_merken, "J": ja_merken, "A": vorschl_merken,
         "W": roh_merken, "E": roh_merken, "K": roh_merken, "Z": roh_merken, "M": roh_merken, "L": leiter_merken}


TRENN = "\n<<GF>>\n"   # 07.12. (ntfy 429): PC schickt alle neuen Exporte einer Runde als EIN Paket scan_paket_<zeit>.txt


def eintrag(art, key, roh, schon):
    """Ein Export (V/N/B/S/F/J/A/W/E/K/Z/L/M) verarbeiten; gibt neue Zeilen zurück."""
    if key in schon:
        return 0
    if art in "BSFJAWEKZLM":
        n = EXTRA[art](roh); schon[key] = int(dt.datetime.now(dt.timezone.utc).timestamp())
        return n
    z = zerlegen(roh)
    return schreiben(*z, schon) if z else 0


def aus_ntfy(topic, schon):
    url = f"https://ntfy.sh/{topic}-scan/json?poll=1&since=12h"
    n = 0
    with urllib.request.urlopen(url, timeout=30) as r:
        for zeile in r.read().decode("utf-8").splitlines():
            try:
                m = json.loads(zeile)
            except ValueError:
                continue
            a = m.get("attachment") or {}
            name = a.get("name") or ""
            mt = re.match(r"scan_([VNBSFJAWEKZLM])(\d+)\.txt$", name)
            paket = re.match(r"scan_paket_\d+\.txt$", name)
            if not (mt or paket) or not a.get("url") or (mt and f"{mt.group(1)}{mt.group(2)}" in schon):
                continue
            try:
                with urllib.request.urlopen(a["url"], timeout=60) as d:
                    roh = d.read().decode("utf-8")
            except Exception as e:  # Anhang abgelaufen o. ä.
                print("scans: Anhang nicht abrufbar", name, e)
                continue
            teile = roh.split(TRENN) if paket else [roh]
            for t in teile:
                t = t.strip()
                k = re.match(r"([VNBSFJAWEKZLM])\|(\d+)\|", t)
                if not k:
                    continue
                try:
                    n += eintrag(k.group(1), f"{k.group(1)}{k.group(2)}", t, schon)
                except Exception as e:
                    print("scans: Eintrag fehlerhaft", name, k.group(0), e)
    return n


LUA = r'''
dofile(arg[1])
for _, v in ipairs(GoldForeverDB.vollKurz or {}) do if v.s then io.write("V|", string.format("%.0f", v.t), "|", v.auk or 0, "|", v.s, "\n") end end
for _, v in ipairs(GoldForeverDB.snStunden or {}) do if v.s then io.write("N|", string.format("%.0f", v.t), "|0|", v.s, "\n") end end
local b = {}
for _, x in ipairs(((GoldForeverDB.bilanz or {}).buch) or {}) do if (x.art == "kauf" or x.art == "verk") and x.id then
  b[#b + 1] = string.format("%.0f:%s:%d:%d:%.0f:%s:%.0f", x.t, x.art == "kauf" and "k" or "v", x.id, x.n or 0, x.betrag or 0, tostring(x.r or (x.v and "vorschlag") or "handkauf"):gsub("[^%w%-]", ""), x.ziel or 0) end end
io.write("B|0|", #b, "|", table.concat(b, ";"), "\n")
local a = {}
for _, x in ipairs(GoldForeverDB.aktionen or {}) do if x.a == "vorschl" and x.id then
  a[#a + 1] = string.format("%.0f:%d:%d:%.0f:%s:%.0f:%.0f", x.t, x.id, x.n or 0, x.p or 0, tostring(x.r or "?"):gsub("[^%w%-]", ""), x.z or 0, x.m or 0) end end
io.write("A|0|", #a, "|", table.concat(a, ";"), "\n")
'''


def aus_sv(pfad, schon):
    with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as f:
        f.write(LUA); skript = f.name
    try:
        roh = subprocess.run(["texlua", skript, pfad], capture_output=True, text=True, check=True).stdout
    finally:
        os.unlink(skript)
    n = 0
    for zeile in roh.splitlines():
        if zeile[:2] in ("B|", "S|", "F|", "J|", "A|"):
            n += EXTRA[zeile[0]](zeile); continue
        z = zerlegen(zeile)
        if z:
            n += schreiben(*z, schon)
    return n


def main():
    schon = json.load(open(ZUSTAND, encoding="utf-8")) if os.path.exists(ZUSTAND) else {}
    if len(sys.argv) > 2 and sys.argv[1] == "--sv":
        n = aus_sv(sys.argv[2], schon)
    else:
        topic = os.environ.get("NTFY_TOPIC", "").strip()
        if not topic:
            print("scans: ohne NTFY_TOPIC nichts zu holen"); return
        try:
            n = aus_ntfy(topic, schon)
        except Exception as e:  # nie den Datenlauf stoppen
            print("scans: Fehler", e); return
    jetzt = int(dt.datetime.now(dt.timezone.utc).timestamp())
    schon = {k: v for k, v in schon.items() if jetzt - v < 14 * 86400}
    os.makedirs(os.path.dirname(ZUSTAND), exist_ok=True)
    json.dump(schon, open(ZUSTAND, "w", encoding="utf-8"))
    print(f"scans: {n} Zeilen neu")


if __name__ == "__main__":
    main()
