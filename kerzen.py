"""Kerzen-Datei für das Terminal (#207, Alex 08.12. 12:48: „jedes Item mit Kerzendiagramm – Rechtsklick, sofort da“).

Aus den Stunden-CSVs (daten/113/JJJJ-MM-TT.csv): je Item und UTC-Tag Eröffnung/Hoch/Tief/Schluss des billigsten Angebots (min)
und die geschätzten Verkäufe (verkauf_schaetzung) des Tages. Nur Items mit Handel (im Schnitt ≥ 1 Verkauf/Tag).
Ausgabe daten/<haus>/GoldForever_Kerzen.lua:
  GoldForeverKerzen = { t0 = <Unix-Zeit UTC-Tag 0>, tage = N, stand = <Unix>, i = { [id] = "o,h,l,c,v,hx,lx;…" } }
  Seit 10.12. (#243/#246, Addon ab 3.5.4): h/l = 90-/10-%-Wert der Stunden-Mindestpreise (mindestens o/c), hx/lx = echtes
  Hoch/Tief, „0“ wenn nicht außerhalb von h/l. Ältere Addons (≤ 3.5.3) lesen nur 5 Felder – darum erst nach 3.5.4.
Zahlen in Basis 36 (Kupfer bzw. Stück), Tag ohne Daten = "". Das Addon zerlegt einen String erst, wenn das Item gezeigt wird.
Nur Marktdaten (öffentlich wie die CSVs). Läuft im Sammel-Workflow höchstens einmal je Stunde (sonst übersprungen).
Aufruf: python kerzen.py [--haus 113] [--tage 35] [--immer]"""
import argparse, csv, datetime as dt, glob, os, re, time

B36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def b36(n):
    n = int(round(float(n)))
    if n <= 0: return "0"
    s = ""
    while n: n, r = divmod(n, 36); s = B36[r] + s
    return s


def docht(e):
    """#243: Docht ohne Einzelstunden-Ausreißer. Labor 113 (09.12., 130 557 Item-Tage): an 10 % der Tage ist das Hoch
    > 1,5 × 90-%-Wert. h/l = 90-/10-%-Wert (mind. Körper o/c), hx/lx = echtes Extrem nur wenn außerhalb, sonst 0."""
    o, hmax, lmin, c, v, ps = e[0], e[1], e[2], e[3], e[4], sorted(e[7])
    n = len(ps)
    if n >= 3: h, l = ps[int(0.9 * (n - 1))], ps[int(0.1 * (n - 1))]
    else: h, l = hmax, lmin
    h = max(h, o, c); l = min(l, o, c)
    return [o, h, l, c, v, hmax if hmax > h else 0, lmin if lmin < l else 0]


def bauen(ordner, tage):
    dateien = sorted(glob.glob(os.path.join(ordner, "20*.csv")))[-tage:]
    tage_liste = [os.path.basename(f)[:10] for f in dateien]
    pos = {t: k for k, t in enumerate(tage_liste)}
    k = {}   # id -> {tag: [o, h, l, c, v, t_o, t_c]}
    for f in dateien:
        tag = os.path.basename(f)[:10]
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                try: p = int(float(r["min"] or 0))
                except ValueError: continue
                if p <= 0: continue
                iid = int(r["item_id"]); z = r["zeit_utc"]
                try: v = float(r.get("verkauf_schaetzung") or 0)
                except ValueError: v = 0
                e = k.setdefault(iid, {}).get(tag)
                if e is None: k[iid][tag] = [p, p, p, p, v, z, z, [p]]
                else:
                    if z < e[5]: e[0], e[5] = p, z
                    if z >= e[6]: e[3], e[6] = p, z
                    e[1] = max(e[1], p); e[2] = min(e[2], p); e[4] += v; e[7].append(p)
    n = len(tage_liste); zeilen = {}
    for iid, tg in k.items():
        if sum(e[4] for e in tg.values()) < n: continue
        z = [""] * n
        for tag, e in tg.items(): z[pos[tag]] = ",".join(b36(x) for x in docht(e))
        zeilen[iid] = ";".join(z)
    t0 = int(dt.datetime.strptime(tage_liste[0], "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp()) if tage_liste else 0
    return t0, n, zeilen


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--haus", default="113"); ap.add_argument("--tage", type=int, default=35)
    ap.add_argument("--immer", action="store_true"); ap.add_argument("--aus", default=None)
    a = ap.parse_args()
    ordner = os.path.join("daten", a.haus); aus = a.aus or os.path.join(ordner, "GoldForever_Kerzen.lua")
    if not a.immer and os.path.exists(aus):
        with open(aus, encoding="utf-8") as fh: m = re.search(r"stand = (\d+)", fh.read(200))
        if m and time.time() - int(m.group(1)) < 3000: print("kerzen: jünger als 50 Min. – übersprungen"); raise SystemExit(0)
    t0, n, Z = bauen(ordner, a.tage)
    with open(aus, "w", encoding="utf-8") as f:
        f.write(f"GoldForeverKerzen = {{ t0 = {t0}, tage = {n}, stand = {int(time.time())}, i = {{\n")
        for iid in sorted(Z): f.write(f'[{iid}]="{Z[iid]}",\n')
        f.write("} }\n")
    print(f"kerzen: {len(Z)} Items × {n} Tage → {aus} ({os.path.getsize(aus) // 1024} KB)")
