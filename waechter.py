"""Wächter-Vorarbeit (stündlich auf GitHub, ohne Tokens) – Wunsch Alex 27.11.:
„der Wächter soll unser Gehirn sein … aus den letzten 24 Std. lernen … mir Items zum Scannen vorschlagen“.

Rechnet aus den stündlichen AH-Daten je Item:
  verpasst – Kauf-Tiefs und Verkaufs-Hochs der letzten 24 Std. (auch wenn Alex offline war)
  blick    – Items, die gerade in Bewegung sind (Tief, fällt, steigt, geflutet, leergekauft)
  auftrag  – Items, die Alex im Spiel einmal suchen soll (Tief jetzt oder wiederkehrendes Muster)
Ergebnis landet als GoldForeverData.waechter in der Datendatei (datendatei.py) und als waechter.json.
"""
import csv
import datetime as dt
import glob
import json
import os
from collections import defaultdict
from statistics import median

try:
    from zoneinfo import ZoneInfo
    BERLIN = ZoneInfo("Europe/Berlin")
except Exception:  # pragma: no cover
    BERLIN = dt.timezone(dt.timedelta(hours=1))

# Schwellen (Startwerte; der Cloud-Wächter/die Wochenanalyse können sie über die Lern-Datei regel.waechter anpassen –
# das Addon nutzt dort eigene Werte, dieses Skript bleibt bewusst einfach)
KAUF_TIEF = 0.85      # Preis <= 85 % von üblich = Kauf-Tief
VERK_HOCH = 1.15      # Preis >= 115 % von üblich = Verkaufs-Hoch
MIN_UMSATZ = 20       # Verkäufe/Tag, darunter uninteressant
MIN_GEWINN = 5000     # 50s möglicher Gewinn, sonst nicht melden
FLUT = 2.0            # Stück im AH >= 2x üblich
LEER = 0.35           # Stück im AH <= 35 % von üblich


def regeln_laden(ordner):
    """basis/waechter_regel.json (schreibt die Wochenanalyse) überschreibt die Startwerte."""
    g = globals()
    try:
        r = json.load(open(os.path.join(ordner, "basis", "waechter_regel.json"), encoding="utf-8"))
    except Exception:
        return
    for k, v in r.items():
        if k.isupper() and k in g and isinstance(v, (int, float)):
            g[k] = v


def _z(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def laden(ordner, ids, tage=15):
    """Je Item [(unix, min, stueck, bis5, verkaufspreis, verkauft)] der letzten <tage> Tage (stündlich)."""
    dateien = sorted(glob.glob(os.path.join(ordner, "20*.csv")))[-tage:]
    r = defaultdict(list)
    jetzt = 0
    for d in dateien:
        with open(d, newline="", encoding="utf-8") as f:
            for z in csv.DictReader(f):
                try:
                    iid = int(z["item_id"])
                except (KeyError, ValueError):
                    continue
                if iid not in ids:
                    continue
                p = _z(z.get("min"))   # MINDESTPREIS-OK: Tageshoch/Zyklen/Rhythmus – Kauf-Fenster und Kaufgrenze aus billigen Angeboten; Verkaufs-Fenster aus echten Verkäufen brachte außerhalb der Lerntage keinen Vorteil (#68, labor/robust_vergleich.py)
                if not p or p <= 0:
                    continue
                u = int(dt.datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc).timestamp())
                r[iid].append((u, int(p), int(_z(z.get("stueck")) or 0), int(_z(z.get("stueck_bis_5pct")) or 0),
                               int(_z(z.get("verkauf_preis_median")) or 0), int(_z(z.get("verkauf_umsatz")) or 0)))
                jetzt = max(jetzt, u)
    for v in r.values():
        v.sort()
    return r, jetzt


def _std(u):
    return dt.datetime.fromtimestamp(u, dt.timezone.utc).astimezone(BERLIN).hour


def rechnen(ordner, ids, kenn, namen=None, stamm=None):
    """kenn = kennzahlen.json['items'] (vt = Verkäufe/Tag, sta = üblicher Bestand)."""
    regeln_laden(ordner)
    namen, stamm = namen or {}, stamm or {}
    # ganzer Markt (für Segmente): alle Items mit genug Umsatz
    ids0 = set(ids)
    ids = set(ids) | {int(k) for k, v in kenn.items() if k.isdigit() and (v.get("vt") or 0) >= MIN_UMSATZ}
    reihen, jetzt = laden(ordner, ids)
    if not jetzt:
        return None
    ab24, ab6 = jetzt - 24 * 3600, jetzt - 6 * 3600
    verpasst, blick, auftrag = [], [], []
    for iid, pkt in reihen.items():
        k = kenn.get(str(iid)) or {}
        vt = k.get("vt") or 0
        if vt < MIN_UMSATZ or len(pkt) < 48:
            continue
        woche = [p for (u, p, *_r) in pkt if u < ab24]
        if len(woche) < 24:
            continue
        R = median(woche)                      # üblich = Median der stündlichen Mindestpreise vor den letzten 24 Std.
        sta = k.get("sta") or median([x[2] for x in pkt]) or 1
        heute = [x for x in pkt if x[0] >= ab24]
        if not heute:
            continue
        menge = max(1, int(vt * 0.1))          # was man realistisch kaufen/verkaufen kann: 10 % vom Tagesumsatz
        st_ = stamm.get(str(iid)) if isinstance(stamm, dict) else None
        ausruestung = isinstance(st_, dict) and st_.get("k") in ("Rüstung", "Waffe")
        # --- verpasst: tiefster Preis (Kauf) und höchster Preis (Verkauf) der letzten 24 Std.
        # 30.11. W8 (Robuste Preise): nie das einzelne Tagestief – erst ab 2 Stunden unter der Grenze, Preis = zweitbilligste Stunde
        tiefs = sorted((x for x in heute if x[1] <= R * KAUF_TIEF), key=lambda x: x[1])
        if len(tiefs) >= 2 and not ausruestung:
            tief = tiefs[1]
            n = min(menge, max(tief[3], 1))
            g = int((R * 0.95 - tief[1]) * n)
            if g >= MIN_GEWINN:
                verpasst.append({"id": iid, "art": "kauf", "p": tief[1], "R": int(R), "t": tief[0], "h": _std(tief[0]), "n": n, "gewinn": g})
        # Verkaufs-Hoch nur mit echten Verkäufen (geschätzter Verkaufspreis der Stunde >= 115 % und Stück verkauft)
        # 30.11. W8: mind. 2 Stunden mit echten Verkäufen über der Grenze, Preis höchstens 115 % vom echten 7-Tage-VK, keine Ausrüstung
        hochs = [x for x in heute if x[4] >= R * VERK_HOCH and x[5] > 0]
        if len(hochs) >= 2 and not ausruestung:
            n = min(menge, sum(x[5] for x in hochs))
            vp = int(median([x[4] for x in hochs]))
            if k.get("vp"):
                vp = min(vp, int(k["vp"] * 1.15))
            g = int((vp * 0.95 - R) * n)
            if g >= MIN_GEWINN:
                bst = max(hochs, key=lambda x: x[5])
                verpasst.append({"id": iid, "art": "verk", "p": vp, "R": int(R), "t": bst[0], "h": _std(bst[0]), "n": n, "gewinn": g})
        # --- im Blick: Zustand jetzt
        u, p, q, b5 = pkt[-1][:4]
        vor6 = [x[1] for x in pkt if ab6 - 3600 <= x[0] <= ab6 + 3600]
        tr6 = (p / median(vor6) - 1) * 100 if vor6 else 0
        art = None
        if q >= sta * FLUT and p < R:
            art, txt = "flut", "Markt geflutet (%.1fx üblich) – nicht kaufen" % (q / sta)
        elif p <= R * KAUF_TIEF:
            art, txt = "tief", "%d %% unter üblich – im AH prüfen" % round((1 - p / R) * 100)
        elif q <= sta * LEER and p >= R:
            art, txt = "leer", "fast leergekauft (%d statt %d) – Preisspitze: verkaufen, nicht kaufen" % (q, sta)
        elif tr6 <= -15:
            art, txt = "faellt", "fällt seit 6 Std. (%d %%)" % round(tr6)
        elif tr6 >= 15:
            art, txt = "steigt", "Preisspitze (+%d %% in 6 Std.) – verkaufen, nicht nachkaufen" % round(tr6)
        if art:
            wert = int(abs(R - p) * menge)
            if wert >= MIN_GEWINN or art in ("flut", "leer"):
                blick.append({"id": iid, "art": art, "text": txt, "p": p, "R": int(R), "wert": wert})
        # --- Scan-Auftrag: Tief jetzt, oder Tief kam an >= 3 der letzten 7 Tage zur selben Stunde wieder
        if art == "tief":
            auftrag.append({"id": iid, "text": "jetzt suchen – war %d %% unter üblich" % round((1 - p / R) * 100), "wann": "jetzt", "wert": int((R * 0.95 - p) * menge)})
        else:
            tage = defaultdict(lambda: 10 ** 12)
            for (uu, pp, *_r) in pkt:
                if pp <= R * KAUF_TIEF:
                    tag = dt.datetime.fromtimestamp(uu, dt.timezone.utc).astimezone(BERLIN).strftime("%Y-%m-%d")
                    tage[(tag, _std(uu))] = min(tage[(tag, _std(uu))], pp)
            je_std = defaultdict(set)
            for (tag, h) in tage:
                je_std[h].add(tag)
            if je_std:
                h, tg = max(je_std.items(), key=lambda kv: len(kv[1]))
                if len(tg) >= 3:
                    auftrag.append({"id": iid, "text": "oft billig um %d Uhr (%d von 7 Tagen)" % (h, len(tg)), "wann": "%d Uhr" % h,
                                    "h": h, "wert": int(R * (1 - KAUF_TIEF) * menge)})
    seg, zus, idx = segmente(reihen, jetzt, kenn, namen, stamm)
    # Segment je Item (nur Items der Datendatei) – damit Tooltip/Wächter im Spiel den Markt des Items kennen
    itemseg = {}
    for iid in ids0:
        sg = segment(iid, namen.get(iid), stamm)
        if sg and any(x["name"] == sg for x in seg):
            itemseg[iid] = sg
    verpasst.sort(key=lambda x: -x["gewinn"])
    blick.sort(key=lambda x: -x["wert"])
    # Prognose-Kern (#44/#47, Wächter liest den Plan): die besten Kauf-Pläne der letzten Stunde kommen vorne in den
    # Scan-Auftrag – das Addon braucht für die Prognose-Karte einen frischen AH-Preis
    prog = []
    try:
        pg = json.load(open(os.path.join(ordner, "prognose.json"), encoding="utf-8"))
        schon = {x["id"] for x in auftrag}
        for k, v in pg.get("items", {}).items():
            if "kauf" in v and (v.get("anteil") or 0) > 0 and int(k) not in schon:
                prog.append({"id": int(k), "text": "jetzt suchen – Prognose: %d %% unter Niveau, Chance %d %%" % (
                    round((1 - v["kauf"] / v["nv"]) * 100), round(v["p"] * 100)), "wann": "jetzt", "prognose": True,
                    "wert": int(v.get("eg") or v["r"] * v["kauf"] * (v.get("menge") or 1)), "rang": v["p"] * v["r"]})
        # Suchen kostet Zeit: nur Pläne mit Chance >= 60 % und >= 50s erwartetem Gewinn, die wertvollsten zuerst
        prog = [x for x in prog if x["rang"] > 0 and x["wert"] >= 5000 and "Chance" in x["text"] and int(x["text"].split("Chance ")[1].split(" ")[0]) >= 60]
        prog.sort(key=lambda x: -x["wert"])
        for x in prog:
            x.pop("rang", None)
    except Exception:
        prog = []
    auftrag.sort(key=lambda x: -x["wert"])
    auftrag = prog[:8] + auftrag
    # Verkaufs-Hochs: mehr behalten – das Addon filtert auf die eigene Ware
    vk = [x for x in verpasst if x["art"] == "kauf"][:25] + [x for x in verpasst if x["art"] == "verk"][:80]
    sig = signale_pruefen(ordner, reihen, jetzt, blick, zus, idx)
    zyk, zyk_gold = zyklen(reihen, jetzt, kenn)
    try:
        th = tageshoch(reihen, jetzt, kenn, stamm)
    except Exception as e:  # nie die Datendatei verhindern
        print("Tageshoch fehlgeschlagen:", e); th = []
    try:
        schatten_handel(ordner, reihen, jetzt, kenn, namen, stamm)
    except Exception as e:  # nie die Datendatei verhindern
        print("Schatten-Handel fehlgeschlagen:", e)
    # 2.91 (#9, ja Alex 30.11. 23:47): Schatten-Handel kompakt ins Addon – Quote je Bereich|Block|Stufe und Bereich|Stufe
    sch = {}
    try:
        sj = json.load(open(os.path.join(ordner, "schatten.json"), encoding="utf-8"))
        sch = {"bz": {x["k"]: x["quote"] for x in sj.get("bereichZeit", []) if x.get("n", 0) >= 10},
               "b": {x["k"]: x["quote"] for x in sj.get("bereich", []) if x.get("n", 0) >= 10},
               "stufen": sorted({x["k"] for x in sj.get("stufe", [])})}
    except Exception as e:
        print("Schatten kompakt fehlgeschlagen:", e)
    try:
        rw = raidwelle(ordner, jetzt, kenn)
    except Exception as e:  # nie die Datendatei verhindern
        print("Raid-Welle fehlgeschlagen:", e); rw = None
    try:
        rh = rhythmus(reihen, jetzt, kenn, stamm)
    except Exception as e:  # nie die Datendatei verhindern
        print("Rhythmus fehlgeschlagen:", e); rh = []
    return {"stand": jetzt, "zyklen": zyk, "zyklenGold": zyk_gold, "tageshoch": th, "rhythmus": rh, "schatten": sch, "raidwelle": rw, "signale": sig, "verpasst": vk, "segmente": seg, "zusammenhang": zus, "itemseg": itemseg, "blick": blick[:25], "auftrag": auftrag[:18],
            "regel": {"kaufTief": KAUF_TIEF, "verkHoch": VERK_HOCH, "minUmsatz": MIN_UMSATZ, "flut": FLUT}}


# ---------------------------------------------------------------- Märkte und Zusammenhänge (Wunsch Alex 27.11. 21:27:
# „wo wächst gerade was, in welchem Bereich Kräuter, ob Tränke dadurch steigen – Zusammenhänge erkennen“)
KRAEUTER = ("friedensblume silberblatt erdwurzel maguskönigskraut wilddornrose flitzdistel beulengras wildstahlblume königsblut "
            "lebenswurz golddorn khadgars grabmoos würgetang blassblatt winterbiss feuerblüte sonnengras blindkraut "
            "bergsilberweisling traumblatt gromsblut pestblüte eiskappe lotus sansam geisterpilz arthas").split()
EDEL = "jade citrin aquamarin sternrubin tigerauge schattenedelstein moosachat mondstein smaragd saphir diamant azerothischer opal perle".split()
UNTERKLASSE = {"Kräuter": "Kräuter", "Kraut": "Kräuter", "Leder": "Leder", "Stoff": "Stoff", "Fleisch": "Fleisch", "Elementar": "Elementar",
               "Verzauberkunst": "Verzauberung", "Trank": "Tränke", "Elixier": "Elixiere", "Fläschchen": "Fläschchen",
               "Essen & Trinken": "Speisen", "Verband": "Verbände", "Schriftrolle": "Schriftrollen", "Edelstein": "Edelsteine",
               "Tränke": "Tränke", "Elixiere": "Elixiere", "Verbände": "Verbände", "Kochkunst": "Fleisch", "Teile": "Ingenieurskunst",
               "Sprengstoff": "Ingenieurskunst", "Gerät": "Ingenieurskunst"}
# bekannte Ketten Rohstoff -> Produkt (werden mit den Daten geprüft)
KETTEN = [("Kräuter", "Tränke"), ("Kräuter", "Elixiere"), ("Kräuter", "Fläschchen"), ("Erz", "Barren"), ("Leder", "Lederrüstung"),
          ("Stoff", "Verbände"), ("Stoff", "Stoffrüstung"), ("Fleisch", "Speisen"), ("Barren", "Ingenieurskunst"),
          ("Elementar", "Tränke"), ("Verzauberung", "Schriftrollen")]


def segment(iid, name, stamm):
    st = stamm.get(str(iid)) or {}
    n = (name or st.get("n") or "").lower()
    u = st.get("u") or ""
    if u in UNTERKLASSE:
        return UNTERKLASSE[u]
    if u == "Metall & Stein":
        return "Barren" if "barren" in n else ("Erz" if "erz" in n else None)
    if any(k in n for k in KRAEUTER) or n.endswith(("kraut", "blatt", "blüte", "wurz", "moos")):
        return "Kräuter"
    if "fläschchen" in n:
        return "Fläschchen"
    if "elixier" in n:
        return "Elixiere"
    if "trank" in n:
        return "Tränke"
    if "verband" in n:
        return "Verbände"
    if "schriftrolle" in n or n.startswith("rolle der"):
        return "Schriftrollen"
    if n.endswith("barren"):
        return "Barren"
    if n.endswith("erz"):
        return "Erz"
    if "leder" in n or "balg" in n:
        return "Leder" if not any(k in n for k in ("weste", "hose", "handschuh", "gürtel", "stiefel", "umhang", "schultern")) else "Lederrüstung"
    if (n.endswith("stoff") and "farbstoff" not in n) or "stoffballen" in n:
        return "Stoff"
    if any(k in n for k in EDEL):
        return "Edelsteine"
    if "elementar" in n or "herz des feuers" in n:
        return "Elementar"
    if any(k in n for k in ("essenz", "staub", "splitter", "scherbe")):
        return "Verzauberung"
    if any(k in n for k in ("fleisch", "flanke", "rippchen", "lunge", "schenkel")):
        return "Fleisch"
    if any(k in n for k in ("steak", "eintopf", "kebab", "suppe", "braten", "kuchen", "omelett")):
        return "Speisen"
    return None


def _tag(u):
    return dt.datetime.fromtimestamp(u, dt.timezone.utc).astimezone(BERLIN).strftime("%Y-%m-%d")


def _korr(a, b):
    n = len(a)
    if n < 5:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (va * vb) ** 0.5


def segmente(reihen, jetzt, kenn, namen, stamm):
    """Preis-Index je Markt-Segment (100 = eigener 14-Tage-Median der Items) + Ketten Rohstoff -> Produkt."""
    heute = _tag(jetzt)
    je = defaultdict(lambda: defaultdict(list))   # seg -> tag -> [verhältnis]
    items = defaultdict(list)
    for iid, pkt in reihen.items():
        vt = (kenn.get(str(iid)) or {}).get("vt") or 0
        if vt < MIN_UMSATZ:
            continue
        sg = segment(iid, namen.get(iid), stamm)
        if not sg:
            continue
        tage = defaultdict(list)
        for x in pkt:
            tage[_tag(x[0])].append(x[1])
        tm = {t: median(v) for t, v in tage.items() if len(v) >= 4}
        if len(tm) < 7:
            continue
        basis = median(tm.values())
        if basis <= 0:
            continue
        for t, v in tm.items():
            je[sg][t].append(v / basis)
        items[sg].append(iid)
    idx = {}
    for sg, tg in je.items():
        if len(items[sg]) < 3:
            continue
        idx[sg] = {t: median(v) * 100 for t, v in tg.items() if len(v) >= 3}
    tage_alle = sorted({t for v in idx.values() for t in v})
    seg = []
    for sg, s in idx.items():
        if heute not in s:
            continue
        ts = sorted(s)
        jetzt_i = s[heute]
        vor3 = s.get(ts[-4]) if len(ts) >= 4 else None
        tr3 = round((jetzt_i / vor3 - 1) * 100) if vor3 else 0
        seg.append({"name": sg, "n": len(items[sg]), "index": round(jetzt_i), "tr3": tr3,
                    "verlauf": [round(s[t]) for t in ts[-7:]]})
    seg.sort(key=lambda x: -abs(x["tr3"]))
    # Zusammenhänge: Tagesänderung Rohstoff am Tag t gegen Produkt am Tag t+1 (Folgt das Produkt?)
    zus = []
    def aend(sg):
        s = idx[sg]
        return {t2: s[t2] / s[t1] - 1 for t1, t2 in zip(tage_alle, tage_alle[1:]) if t1 in s and t2 in s}
    for a, b in KETTEN:
        if a not in idx or b not in idx:
            continue
        da, db = aend(a), aend(b)
        paare = [(da[t1], db[t2]) for t1, t2 in zip(tage_alle, tage_alle[1:]) if t1 in da and t2 in db]
        r_folge = _korr([p[0] for p in paare], [p[1] for p in paare])
        gleich = [(da[t], db[t]) for t in da if t in db]
        r_gleich = _korr([p[0] for p in gleich], [p[1] for p in gleich])
        sa = next((x for x in seg if x["name"] == a), None)
        sb = next((x for x in seg if x["name"] == b), None)
        if not sa or not sb:
            continue
        r = max([x for x in (r_folge, r_gleich) if x is not None] or [0])
        text = "%s %+d %% in 3 Tagen, %s %+d %%" % (a, sa["tr3"], b, sb["tr3"])
        if abs(sa["tr3"]) >= 8 and r >= 0.4 and abs(sb["tr3"]) < abs(sa["tr3"]) / 2:
            text += " – %s folgt meist %s: %s jetzt %s" % (b, "einen Tag später" if (r_folge or 0) >= (r_gleich or 0) else "am selben Tag",
                                                          b, "kaufen/halten" if sa["tr3"] > 0 else "nicht kaufen")
            stufe = "chance" if sa["tr3"] > 0 else "achtung"
        elif r >= 0.4:
            stufe, text = "info", text + " – laufen meist zusammen"
        else:
            stufe, text = "info", text + " – noch kein klarer Zusammenhang"
        zus.append({"von": a, "zu": b, "r": round(r, 2), "rFolge": round(r_folge, 2) if r_folge is not None else None,
                    "tage": len(paare), "stufe": stufe, "text": text})
    zus.sort(key=lambda x: (x["stufe"] == "info", -x["r"]))
    return seg, zus, idx


# ---------------------------------------------------------------- Signale prüfen sich selbst (Wunsch Alex 27.11. 22:13)
# Jedes Signal (blick: tief/steigt/leer/faellt/flut, Kette „chance“) wird gemerkt und 24–48 Std. später gegen die echten
# Preise geprüft. Ergebnis: Trefferquote je Signal-Art (14 Tage) – Grundlage für „Lockern auf Probe“.
SIGNAL_TAGE = 14


def _nach(pkt, t, von_h, bis_h):
    return [x for x in pkt if t + von_h * 3600 <= x[0] <= t + bis_h * 3600]


def signale_pruefen(ordner, reihen, jetzt, blick, zus, idx):
    pfad = os.path.join(ordner, "signale.json")
    try:
        log = json.load(open(pfad, encoding="utf-8"))
    except Exception:
        log = []
    zuletzt = {}
    for e in log:
        zuletzt[(e[1], e[2])] = max(zuletzt.get((e[1], e[2]), 0), e[0])
    def merken(iid, art, p, R):
        if jetzt - zuletzt.get((iid, art), 0) >= 12 * 3600:
            log.append([jetzt, iid, art, p, R, None])
            zuletzt[(iid, art)] = jetzt
    for b in blick[:60]:   # die 60 wichtigsten je Lauf (nach möglichem Gewinn), sonst wird die Datei zu groß
        merken(b["id"], b["art"], b["p"], b["R"])
    heute = _tag(jetzt)
    for z in zus:
        if z["stufe"] == "chance" and z["zu"] in idx and heute in idx[z["zu"]]:
            merken("kette:" + z["von"] + ">" + z["zu"], "kette", round(idx[z["zu"]][heute], 1), 0)
    # prüfen: Signale, die 48 Std. alt sind (Ketten: 2 Tage), Ergebnis e[5] = [treffer 0/1, änderung %]
    for e in log:
        if e[5] is not None or jetzt - e[0] < 48 * 3600:
            continue
        t, iid, art, p = e[0], e[1], e[2], e[3]
        if art == "kette":
            zu = iid.split(">")[1]
            s2 = idx.get(zu, {})
            spaeter = [v for d, v in s2.items() if _tag(t + 86400) <= d <= _tag(t + 2 * 86400)]
            if spaeter and p:
                ae = max(spaeter) / p - 1
                e[5] = [1 if ae >= 0.03 else 0, round(ae * 100, 1)]
            continue
        pkt = reihen.get(iid)
        if not pkt or not p:
            e[5] = [0, 0]
            continue
        spaet = _nach(pkt, t, 1, 48)
        if not spaet:
            continue
        hoch = max(x[1] for x in spaet)
        p24 = [x[1] for x in _nach(pkt, t, 20, 28)]
        p24 = median(p24) if p24 else spaet[-1][1]
        if art == "tief":      # Kauf hätte sich gelohnt: typischer Preis 12–48 Std. danach bringt >= 5 % nach Gebühr
            spaeter = [x[1] for x in _nach(pkt, t, 12, 48)]
            ae = (median(spaeter) if spaeter else hoch) * 0.95 / p - 1
            e[5] = [1 if ae >= 0.05 else 0, round(ae * 100, 1)]
        elif art in ("steigt", "leer"):
            ae = p24 / p - 1
            e[5] = [1 if ae >= 0.05 else 0, round(ae * 100, 1)]
        else:                  # faellt / flut: Warnung richtig, wenn der Preis nicht wieder steigt
            ae = p24 / p - 1
            e[5] = [1 if ae <= 0.02 else 0, round(ae * 100, 1)]
    ab = jetzt - SIGNAL_TAGE * 86400
    log = [e for e in log if e[0] >= ab]
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(log, f, separators=(",", ":"))
    erg = defaultdict(lambda: {"n": 0, "treffer": 0, "werte": []})
    for e in log:
        if e[5] is None:
            continue
        g = erg[e[2]]
        g["n"] += 1; g["treffer"] += e[5][0]; g["werte"].append(e[5][1])
    out = {}
    for art, g in erg.items():
        out[art] = {"n": g["n"], "treffer": g["treffer"], "quote": round(g["treffer"] / g["n"] * 100) if g["n"] else None,
                    "aenderung": round(median(g["werte"]), 1) if g["werte"] else None}
    out["offen"] = sum(1 for e in log if e[5] is None)
    return out


# ---------------------------------------------------------------- Zyklen: billig kaufen -> später teuer verkaufen (Wunsch Alex
# 28.11. 07:52: „um 22 Uhr Preistief, ab 6 Uhr Preishoch und ich war nicht online – wie stark fließt das ein?“)
# Je Item und 3-Stunden-Block: an wie vielen der letzten 14 Tage war der billigste Preis im Block so tief, dass innerhalb der
# nächsten 24 Std. ECHTE Verkäufe (geschätzter Verkaufspreis der Stunde) nach 5 % Gebühr >= 10 % Gewinn brachten?
# Ergebnis = Fahrplan „kaufen 21–24 Uhr, verkaufen 6–9 Uhr“ inkl. Trefferquote und Gold pro Tag. Weil Auktionen 24 Std. laufen,
# lässt sich so ein Zyklus auch offline nutzen: abends kaufen, sofort zum Zielpreis einstellen.
ZYK_MIN_TAGE = 7
ZYK_QUOTE = 0.4       # 29.11.: ehrliche Quote (Preis <= kaufBis UND Verkauf >= Ziel), Prüfstand Variante G
ZYK_RENDITE = 0.10
ZYK_MIN_GOLD = 5000      # 50s pro Tag (erwartet)


def zyklen(reihen, jetzt, kenn):
    out = []
    ab = jetzt - 14 * 86400
    for iid, pkt in reihen.items():
        k = kenn.get(str(iid)) or {}
        vt = k.get("vt") or 0
        if vt < 50:
            continue
        pk = [x for x in pkt if x[0] >= ab]
        if len(pk) < 24 * ZYK_MIN_TAGE:
            continue
        verk = [(x[0], x[4]) for x in pk if x[4] > 0 and x[5] > 0]
        if len(verk) < 10:
            continue
        # 29.11. 22:15 (Prüfstand zyk3, 7 Testtage): Tagespreis = MEDIAN der stündlichen Mindestpreise im Block (vorher das
        # einzelne Tagestief = 1–2 Stück, im AH nie zu bekommen -> 0 von 40 Zyklen kaufbar). kaufBis = Median dieser Tagespreise,
        # Quote ehrlich = Tage mit Tagespreis <= kaufBis UND danach echtem Verkauf >= Ziel. Ergebnis: Treffer je Fenster-Scan
        # 9 % -> 19 %, Erwartung bei 1 Scan pro Fenster 3,1g -> 6,1g/Tag.
        bloecke = defaultdict(lambda: defaultdict(list))   # block -> tag -> [(min, zeit)]
        for x in pk:
            lok = dt.datetime.fromtimestamp(x[0], dt.timezone.utc).astimezone(BERLIN)
            bloecke[lok.hour // 3][lok.strftime("%Y-%m-%d")].append((x[1], x[0]))
        menge = max(1, int(vt * 0.05))
        bester = None
        vp7 = k.get("vp")
        for bl, tage in bloecke.items():
            erg = []
            for tag, std in tage.items():
                t = min(u for (_p, u) in std)
                if t > jetzt - 24 * 3600:
                    continue            # Zukunft noch nicht bekannt
                p = median([pp for (pp, _u) in std])
                spaeter = [(u, v) for (u, v) in verk if t + 2 * 3600 <= u <= t + 24 * 3600]
                if not spaeter:
                    continue
                bl3 = defaultdict(list)
                for (uu, vv) in spaeter:
                    bl3[_std(uu) // 3].append((uu, vv))
                best = max(bl3.values(), key=lambda l: median([x[1] for x in l]))
                v = median([x[1] for x in best])
                u = best[len(best) // 2][0]
                erg.append((v * 0.95 / p - 1, p, v, _std(u)))
            if len(erg) < ZYK_MIN_TAGE:
                continue
            kauf = int(median([e[1] for e in erg]))
            vk = int(median([e[2] for e in erg]))
            # Robuste Preise (28.11.): Verkaufspreis nie über 115 % vom echten 7-Tage-Verkaufspreis (kennzahlen vp)
            if vp7 and vk > vp7 * 1.15:
                vk = int(vp7 * 1.15)
            treffer = [e for e in erg if e[1] <= kauf and e[2] >= vk]
            quote = len(treffer) / len(erg)
            rend = median([e[0] for e in erg])
            if quote < ZYK_QUOTE:
                continue
            vstd = defaultdict(int)
            for e in treffer:
                vstd[e[3] // 3] += 1
            vb = max(vstd, key=vstd.get) if vstd else None
            gold = int((vk * 0.95 - kauf) * menge * quote)
            if gold < ZYK_MIN_GOLD or vk * 0.95 < kauf * (1 + ZYK_RENDITE):
                continue
            z = {"id": iid, "kh": [bl * 3, bl * 3 + 3], "vh": [vb * 3, vb * 3 + 3] if vb is not None else None,
                 "tage": len(erg), "treffer": len(treffer), "quote": round(quote * 100), "rendite": round(rend * 100),
                 "kaufBis": kauf, "verkauf": vk, "menge": menge, "gold": gold}
            if not bester or z["gold"] > bester["gold"]:
                bester = z
        if bester:
            out.append(bester)
    out.sort(key=lambda z: -z["gold"])
    return out[:40], sum(z["gold"] for z in out[:40])


# ---------------------------------------------------------------- Schatten-Handel (Wunsch Alex 28.11. 08:14: „nicht nur echte
# Daten, die ich verursacht habe – die unzähligen verpassten Trades der GitHub-Sammlung müssen in die Wochenanalyse“)
# Spielt die Kaufregel stündlich auf dem GANZEN Markt durch: virtuell kaufen, wenn der Preis X % unter üblich liegt (genug
# Umsatz, nicht geflutet), virtuell verkaufen zum typischen ECHTEN Verkaufspreis 12–48 Std. später (nach 5 % Gebühr; keine
# Verkäufe = Verlust zum Mindestpreis). Je Rabatt-Stufe, Markt-Bereich, 3-Std.-Block und Wochentag.
# Ergebnis daten/<haus>/schatten.json – Beleg für Cloud-Wächter (Lockern auf Probe) und Wochenanalyse (feine Regeln).
SCHATTEN_STUFEN = [10, 12, 15, 20, 25, 30]
SCHATTEN_TAGE = 13
WT_KURZ = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def schatten_handel(ordner, reihen, jetzt, kenn, namen, stamm):
    ab = jetzt - SCHATTEN_TAGE * 86400
    ende = jetzt - 48 * 3600                     # Zukunft muss bekannt sein
    # 2.92 (Wunsch Alex 01.12. 00:11: „Schatten-Handel der letzten 24 Stunden als Lern-Effekt“): Käufe aus den letzten 12–48 Std.
    # werden mit dem schon bekannten Teil der Zukunft bewertet (ab 12 Std. nach dem Kauf bis jetzt). Gab es dort echte Verkäufe,
    # zählt das Ergebnis; ohne Verkäufe bleibt der Fall offen (kein Raten), außer das Fenster ist schon >= 36 Std. lang
    # (dann Verlust zum Mindestpreis wie sonst). Jüngere Käufe (< 12 Std.) sind nicht bewertbar.
    # Frische Fälle zählen bei den Quoten doppelt (stärkerer Lern-Effekt); getrennt ausgewiesen unter „frisch“.
    ende_frisch = jetzt - 12 * 3600
    roh = []                                     # (stufe, bereich, block, wt, rendite, frisch)
    offen = 0
    for iid, pkt in reihen.items():
        k = kenn.get(str(iid)) or {}
        vt = k.get("vt") or 0
        if vt < MIN_UMSATZ:
            continue
        bereich = segment(iid, namen.get(iid), stamm) or "Sonstiges"
        letzter = {}                             # stufe -> letzte virtuelle Kaufzeit (höchstens alle 12 Std.)
        for j, x in enumerate(pkt):
            t, p, q = x[0], x[1], x[2]
            if t < ab or t > ende_frisch:
                continue
            frisch = t > ende
            vor = [y for y in pkt[max(0, j - 7 * 24):j] if y[0] >= t - 7 * 86400]
            if len(vor) < 72:
                continue
            R = median([y[1] for y in vor])
            sta = median([y[2] for y in vor]) or 1
            if R <= 0 or q >= sta * FLUT:
                continue
            rab = (1 - p / R) * 100
            if rab < SCHATTEN_STUFEN[0]:
                continue
            danach = [y for y in pkt[j + 1:j + 60] if t + 12 * 3600 <= y[0] <= t + 48 * 3600]
            verk = [y[4] for y in danach if y[4] > 0 and y[5] > 0]
            if frisch and not verk:              # Fenster < 36 Std. und noch kein echter Verkauf -> offen
                offen += 1
                rend = None                      # zählt einfach als Fehlschlag (nicht schönrechnen), ohne Rendite
            else:
                vk = median(verk) if verk else (min(y[1] for y in danach) if danach else p * 0.9)
                rend = vk * 0.95 / p - 1
            lok = dt.datetime.fromtimestamp(t, dt.timezone.utc).astimezone(BERLIN)
            bl = lok.hour // 3 * 3
            for st in SCHATTEN_STUFEN:
                if rab >= st and t - letzter.get(st, 0) >= 12 * 3600:
                    letzter[st] = t
                    roh.append((st, bereich, bl, WT_KURZ[lok.weekday()], None if rend is None else round(rend, 3), frisch))
    def auswerten(schluessel, nur=None):
        g = defaultdict(list)
        for r in roh:
            if nur is not None and r[5] != nur:
                continue
            g[schluessel(r)].append(r)
        out = []
        for key, v in g.items():
            if len(v) < 5:
                continue
            gew = [(1 if r[4] is None else (2 if r[5] else 1)) for r in v]   # frische Fälle doppelt, offene einfach
            ok = sum(w for r, w in zip(v, gew) if r[4] is not None and r[4] > 0.02)
            nf = sum(1 for r in v if r[5])
            rd = [r[4] for r in v if r[4] is not None]
            out.append({"k": key, "n": len(v), "nf": nf, "quote": round(ok / sum(gew) * 100),
                        "rendite": round(median(rd) * 100, 1) if rd else 0})
        return out
    frische = [r for r in roh if r[5] and r[4] is not None]
    offen = sum(1 for r in roh if r[5] and r[4] is None)
    erg = {
        "stand": jetzt, "tage": SCHATTEN_TAGE, "trades": len(roh),
        "frisch": {"trades": len(frische), "offen": offen,
                   "quote": round(sum(1 for r in frische if r[4] > 0.02) / (len(frische) + offen) * 100) if frische else None,
                   "bereich": sorted(auswerten(lambda r: "%s|%d" % (r[1], r[0]), nur=True), key=lambda x: -x["n"])[:60]},
        "stufe": sorted(auswerten(lambda r: r[0]), key=lambda x: x["k"]),
        "bereich": sorted(auswerten(lambda r: "%s|%d" % (r[1], r[0])), key=lambda x: (-x["n"])),
        "bereichZeit": sorted([x for x in auswerten(lambda r: "%s|%d|%d" % (r[1], r[2], r[0])) if x["n"] >= 10], key=lambda x: (-x["quote"], -x["n"]))[:150],
        "wochentag": sorted(auswerten(lambda r: "%s|%d" % (r[3], r[0])), key=lambda x: x["k"]),
        "erklaerung": "k = Bereich|Uhrzeit-Block (Start)|Rabatt-Stufe; quote = Anteil mit > 2 % Gewinn nach Gebühr; rendite = Median",
    }
    with open(os.path.join(ordner, "schatten.json"), "w", encoding="utf-8") as f:
        json.dump(erg, f, ensure_ascii=False, separators=(",", ":"))
    return erg


# ---------------------------------------------------------------- Tageshoch für Massenware (W1, „ja“ Alex 30.11. 23:33; ABSPRACHEN #29)
# Alex 30.11. 00:33: bei Massenware (sehr viel Umsatz) kein Labor nötig – aus den letzten Tagen: wird das Tageshoch erreicht,
# wann, wie hoch im Schnitt → Kaufgrenze = Tageshoch × 0,95 / 1,10 und Verkauf im Hoch.
# Tageshoch eines Tages = 90-%-Wert der stündlichen Mindestpreise (keine Einzelspitze, Robuste Preise). Kreislauf-Probe ungesehen:
# Grenze aus den 3 Vortagen, Kauf in der ersten Stunde mit Mindestpreis <= Grenze, Erfolg = in 24 Std. mind. 2 Stunden mit echtem
# Verkaufs-Median >= Tageshoch. Aufgenommen wird ein Item nur mit >= TH_MIN_FAELLE Kauftagen und Quote >= TH_QUOTE
# (Wochenanalyse 30.11.: Magiestoff 12/12, Schweres Leder 11/12, Elementarerde 10/10, Dickes Leder 9/11, Blindkraut 7/9 –
# Unverwüstliches Leder nur 6/11 → nicht dabei).
TH_MIN_STK = 300        # 01.12. #56: 1500 -> 300 Verkäufe/Tag (Quote >= 75 % über >= 7 Fälle bleibt der Schutz)
TH_MIN_UMSATZ = 50000   # 01.12. #56: 30g -> 5g Umsatz/Tag
TH_MIN_FAELLE = 7
TH_QUOTE = 0.75
TH_SPANNE = 1.07        # Tageshoch mind. 7 % über dem Tagestief, sonst lohnt es nicht
KEIN_TH = ("Projektil", "Rüstung", "Waffe", "Rezept", "Behälter", "Köcher")


def _q(werte, anteil):
    w = sorted(werte)
    return w[min(len(w) - 1, int(round(anteil * (len(w) - 1))))]


def tageshoch(reihen, jetzt, kenn, stamm=None):
    stamm = stamm or {}
    heute = dt.datetime.fromtimestamp(jetzt, dt.timezone.utc).astimezone(BERLIN).strftime("%Y-%m-%d")
    out = []
    for iid, pkt in reihen.items():
        k = kenn.get(str(iid)) or {}
        vt, vp = k.get("vt") or 0, k.get("vp") or 0
        if vt < TH_MIN_STK or vt * vp < TH_MIN_UMSATZ:
            continue
        st = stamm.get(str(iid)) if isinstance(stamm, dict) else None
        if isinstance(st, dict) and st.get("k") in KEIN_TH:
            continue
        tage = defaultdict(list)
        for x in pkt:
            lok = dt.datetime.fromtimestamp(x[0], dt.timezone.utc).astimezone(BERLIN)
            tage[lok.strftime("%Y-%m-%d")].append((x[0], lok.hour, x[1], x[4]))
        liste = []
        for tag in sorted(tage):
            x = tage[tag]
            if len(x) < 15:
                continue
            mins = [m for (_u, _h, m, _v) in x]
            bl = defaultdict(list)
            for (_u, h, m, _v) in x:
                bl[h // 3].append(m)
            bmed = {b: median(v) for b, v in bl.items()}
            liste.append({"tag": tag, "hoch": _q(mins, 0.9), "tief": _q(mins, 0.1), "hb": max(bmed, key=bmed.get) * 3,
                          "tb": min(bmed, key=bmed.get) * 3, "x": sorted(x)})
        if len(liste) < 6:
            continue
        verk = [(u, v) for (u, _m, _q2, _b, v, s) in pkt if v > 0 and s > 0]
        n = ok = 0
        gew = []
        for i in range(3, len(liste)):
            ref = median([d["hoch"] for d in liste[i - 3:i]])
            kg = ref * 0.95 / 1.10
            kauf = next(((u, m) for (u, _h, m, _v) in liste[i]["x"] if m <= kg), None)
            if not kauf:
                continue
            fut = [v for (u, v) in verk if kauf[0] < u <= kauf[0] + 24 * 3600]
            if not fut and kauf[0] > jetzt - 24 * 3600:
                continue        # Ergebnis noch offen
            n += 1
            if sum(1 for v in fut if v >= ref) >= 2:
                ok += 1
                gew.append(ref * 0.95 - kauf[1])
        if n < TH_MIN_FAELLE or ok / n < TH_QUOTE:
            continue
        fertig = [d for d in liste if d["tag"] != heute][-7:]
        hoch = int(median([d["hoch"] for d in fertig[-3:]]))
        tief = int(median([d["tief"] for d in fertig]))
        if hoch < tief * TH_SPANNE:
            continue
        if vp and hoch > vp * 1.15:
            hoch = int(vp * 1.15)       # Robuste Preise: Ziel nie über 115 % vom echten 7-Tage-VK
        hb = max(set(d["hb"] for d in fertig), key=[d["hb"] for d in fertig].count)
        tb = max(set(d["tb"] for d in fertig), key=[d["tb"] for d in fertig].count)
        trend = round((fertig[-1]["hoch"] / fertig[0]["hoch"] - 1) * 100) if fertig[0]["hoch"] else 0
        out.append({"id": iid, "hoch": hoch, "kaufBis": int(hoch * 0.95 / 1.10), "tief": tief, "hh": [hb, hb + 3], "th": [tb, tb + 3],
                    "faelle": n, "ok": ok, "quote": round(ok / n * 100), "gewinn": int(median(gew)) if gew else 0, "trend": trend,
                    "menge": max(1, int(vt * 0.6))})
    out.sort(key=lambda z: -(z["quote"] * 1000 + z["faelle"]))
    return out[:60]     # 01.12. (#56, Alex „es kommt nichts“): 25 -> 60 Items, damit zur Tief-Stunde mehr Kandidaten da sind


# ---------------------------------------------------------------- 2.91 W5 Rhythmus Woche / Wochenende (Wochenanalyse 30.11. h,
# ja Alex 30.11. 23:47). „Woche“ = Mo 0 – Fr 12 Uhr, „Wochenende“ = Fr 12 – Mo 0 Uhr (claude/vorschlag-rhythmus.md).
# Ein Item kommt nur rein, wenn in den letzten 2 abgeschlossenen Wochen der Median der Stunden-Mindestpreise am Wochenende
# in DIESELBE Richtung um >= 5 % von der Woche davor abwich. Kauf im billigen Abschnitt, Verkauf im teuren; nur als Probe.
RH_MIN_UMSATZ = 200
RH_MIN_ABW = 0.05
# Nur die 9 Items, die Alex mit W5 freigegeben hat; erwartete Richtung: "we" = am Wochenende teurer, "woche" = billiger am WE
RH_ITEMS = {8846: "we", 2592: "we", 8839: "we", 7067: "we",                 # Gromsblut, Wollstoff, Blindkraut, Elementarerde
            16204: "woche", 13466: "woche", 11137: "woche", 11176: "woche", 12808: "woche"}  # Illusions-, Pestblüte, Visionen-, Traumstaub, Essenz d. Untodes


def _abschnitt(u):
    lok = dt.datetime.fromtimestamp(u, dt.timezone.utc).astimezone(BERLIN)
    wt, h = lok.weekday(), lok.hour           # Mo = 0
    we = wt >= 5 or (wt == 4 and h >= 12)
    # Wochen-Schlüssel: Montag der Woche, zu der die Woche gehört; das Wochenende gehört zur selben Woche
    mo = (lok - dt.timedelta(days=wt)).strftime("%Y-%m-%d")
    return mo, ("we" if we else "woche")


def rhythmus(reihen, jetzt, kenn, stamm=None):
    stamm = stamm or {}
    lok_jetzt = dt.datetime.fromtimestamp(jetzt, dt.timezone.utc).astimezone(BERLIN)
    mo_jetzt = (lok_jetzt - dt.timedelta(days=lok_jetzt.weekday())).strftime("%Y-%m-%d")
    out = []
    for iid, pkt in reihen.items():
        if int(iid) not in RH_ITEMS:
            continue
        k = kenn.get(str(iid)) or {}
        w = defaultdict(lambda: defaultdict(list))
        for x in pkt:
            mo, ab = _abschnitt(x[0])
            w[mo][ab].append(x[1])
        wochen = [mo for mo in sorted(w) if mo < mo_jetzt and len(w[mo]["woche"]) >= 24 and len(w[mo]["we"]) >= 24]
        if len(wochen) < 2:
            continue
        abw = []
        for mo in wochen[-2:]:
            mw, mwe = median(w[mo]["woche"]), median(w[mo]["we"])
            abw.append((mwe / mw - 1) if mw else 0)
        if not all(a >= RH_MIN_ABW for a in abw) and not all(a <= -RH_MIN_ABW for a in abw):
            continue
        letzte = w[wochen[-1]]
        billig = "woche" if abw[0] > 0 else "we"
        if (RH_ITEMS[int(iid)] == "we") != (billig == "woche"):
            continue                                   # Richtung hat sich gedreht -> diese Woche kein Rhythmus
        teuer = "we" if billig == "woche" else "woche"
        kauf = int(median(letzte[billig]))
        verk = int(median(letzte[teuer]))
        vp = k.get("vp")
        if vp and verk > vp * 1.15:
            verk = int(vp * 1.15)
        kauf = min(kauf, int(verk * 0.95 / 1.10))     # immer >= 10 % nach Gebühr
        if kauf < 1 or verk * 0.95 < kauf * 1.10:
            continue
        out.append({"id": iid, "billig": billig, "probe": True, "kaufBis": kauf, "verkauf": verk, "abw": [round(a * 100) for a in abw],
                    "menge": max(1, int((k.get("vt") or 0) * 0.3))})
    out.sort(key=lambda r: -abs(r["abw"][0]) - abs(r["abw"][1]))
    return out[:30]


# ---------------------------------------------------------------- 2.92.5 Raid-Welle (ABSPRACHEN #41, ja Alex 01.12. 07:30)
# Vor einem Raid fallen Raid-Güter langsam (Tief), dann steigen sie gemeinsam. Je Raid-Item (Katalog) Tagesmedian der
# Stunden-Mindestpreise; „gestiegen“ = heute >= 15 % über dem eigenen 14-Tage-Tief; „noch am Tief“ = heute <= 10 % über dem
# Tief und das Vorlauf-Hoch (21 Tage) >= 30 % darüber. Welle = mind. 25 % der Raid-Items mit Daten sind gestiegen.
def raidwelle(ordner, jetzt, kenn):
    kat = json.load(open(os.path.join(ordner, "basis", "gf_katalog.json"), encoding="utf-8"))
    # 2.92.6 (Alex 01.12. 07:37: „bist du sicher, dass es Raid-Ware ist?“): nur direkte Raid-Güter (Tränke, Elixiere,
    # Fläschchen, Essen, Verbände, Rüstungssets) – Material (Art „mat“, z. B. Essenz des Untodes) hängt nur indirekt am Raid
    raid = {int(x) for x, v in kat.get("raid", {}).items() if not (isinstance(v, list) and v and v[0] == "mat")}
    reihen, _ = laden(ordner, raid)
    tage = defaultdict(lambda: defaultdict(list))
    for iid, pkt in reihen.items():
        for x in pkt:
            if x[0] >= jetzt - 21 * 86400:
                t = dt.datetime.fromtimestamp(x[0], dt.timezone.utc).astimezone(BERLIN).strftime("%Y-%m-%d")
                tage[iid][t].append(x[1])
    n, hoch, guenstig = 0, 0, []
    for iid, g in tage.items():
        if (kenn.get(str(iid)) or {}).get("vt", 0) < 20:
            continue
        h = [median(g[t]) for t in sorted(g) if len(g[t]) >= 8]
        if len(h) < 7:
            continue
        n += 1
        p, tief = h[-1], min(h[-14:])
        if p >= tief * 1.15:
            hoch += 1
        elif p <= tief * 1.10 and max(h[:-3]) >= p * 1.30:
            guenstig.append({"id": iid, "p": int(p), "tief": int(tief), "vorher": int(max(h[:-3]))})
    if not n:
        return None
    guenstig.sort(key=lambda x: -x["vorher"] / max(1, x["p"]))
    return {"n": n, "hoch": hoch, "welle": hoch >= n * 0.25, "guenstig": guenstig[:10], "raidstart": kat.get("raidstart")}
