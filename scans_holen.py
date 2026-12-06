"""#86 (Alex 02.12. 22:05): eigene Scans aus dem Spiel (Vollscan + Sniper-Stunden) ins Daten-Repo holen.

Weg: Addon legt beim Ausloggen/Reload die Scans der letzten 26 Std. bereit (GoldForeverDB.scanExport) → PC-Aufgabe lädt
neue als Datei-Anhang an ntfy-Thema <NTFY_TOPIC>-scan hoch (Anhänge 3 Std. abrufbar) → dieser Schritt (stündlich in der
GitHub-Action) holt sie und schreibt
  daten/113/scans/voll_<Tag>.csv    zeit_utc, item_id, min, stueck, auktionen, stueck_bis_5pct
  daten/113/scans/sniper_<Tag>.csv  zeit_utc, item_id, min, max, stueck_min, stueck_max, sichtungen
Ohne Secret NTFY_TOPIC: nichts. Auch direkt aus einer SV-Datei: python3 scans_holen.py --sv GoldForever.lua (Nachtrag).
"""
import csv, datetime as dt, json, os, re, subprocess, sys, tempfile, urllib.request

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
            mt = re.match(r"scan_([VNB])(\d+)\.txt$", name)
            if not mt or f"{mt.group(1)}{mt.group(2)}" in schon or not a.get("url"):
                continue
            try:
                with urllib.request.urlopen(a["url"], timeout=60) as d:
                    roh = d.read().decode("utf-8")
                if mt.group(1) == "B":
                    n += buch_merken(roh); schon[f"B{mt.group(2)}"] = int(dt.datetime.now(dt.timezone.utc).timestamp())
                    continue
                z = zerlegen(roh)
            except Exception as e:  # Anhang abgelaufen o. ä.
                print("scans: Anhang nicht abrufbar", name, e)
                continue
            if z:
                n += schreiben(*z, schon)
    return n


LUA = r'''
dofile(arg[1])
for _, v in ipairs(GoldForeverDB.vollKurz or {}) do if v.s then io.write("V|", string.format("%.0f", v.t), "|", v.auk or 0, "|", v.s, "\n") end end
for _, v in ipairs(GoldForeverDB.snStunden or {}) do if v.s then io.write("N|", string.format("%.0f", v.t), "|0|", v.s, "\n") end end
local b = {}
for _, x in ipairs(((GoldForeverDB.bilanz or {}).buch) or {}) do if (x.art == "kauf" or x.art == "verk") and x.id then
  b[#b + 1] = string.format("%.0f:%s:%d:%d:%.0f:%s:%.0f", x.t, x.art == "kauf" and "k" or "v", x.id, x.n or 0, x.betrag or 0, tostring(x.r or (x.v and "vorschlag") or "handkauf"):gsub("[^%w%-]", ""), x.ziel or 0) end end
io.write("B|0|", #b, "|", table.concat(b, ";"), "\n")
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
        if zeile.startswith("B|"):
            n += buch_merken(zeile); continue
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
