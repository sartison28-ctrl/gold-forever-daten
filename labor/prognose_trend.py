"""#145 (Alex 06.12. 20:02): „72 Std. halten nur, wenn der Markt eine Erholung zeigt – was, wenn er seit Tagen fällt? Ab Freitag
geht der Markt generell ins Minus.“  Teil 1: Prognose-Fälle nach Trend bei Stunde 24 aufteilen (Tages-Medians der echten Verkäufe,
3 Tage zurück: fällt = jeder Tag tiefer als der davor und −10 % in 3 Tagen) und Ausstieg 24 gegen 72 Std. je Gruppe vergleichen.
Teil 2: Wochentags-Muster des ganzen Markts (Index = Tages-Median je Item / Item-Median, Ø über Items mit Absatz).
Aufruf: python3 labor/prognose_trend.py <SV>"""
import math, argparse, datetime as dt, os, statistics as st, sys, glob, csv
from collections import defaultdict
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(__file__)); import ergebnis as E
src = open(os.path.join(os.path.dirname(__file__), "prognose_ausstieg.py"), encoding="utf-8").read()
ns = {"__file__": os.path.join(os.path.dirname(__file__), "prognose_ausstieg.py")}; exec(src.split("ap = argparse")[0], ns); lauf, ek_von = ns["lauf"], ns["ek_von"]
BER = ZoneInfo("Europe/Berlin")

def tagesmed(reihe, bis, tage):
    out = []
    for k in range(tage, 0, -1):
        a, b = bis - dt.timedelta(days=k), bis - dt.timedelta(days=k - 1)
        v = [x[3] for x in reihe if a <= x[0] < b and x[2] > 0 and x[3]]
        out.append(st.median(v) if v else None)
    return out

ap = argparse.ArgumentParser(); ap.add_argument("sv"); ap.add_argument("--daten", default="daten/113"); ap.add_argument("--stunden", type=int, default=300)
a = ap.parse_args()
S = E.sv_lesen(a.sv); jetzt = dt.datetime.now(dt.timezone.utc); ab = jetzt - dt.timedelta(hours=a.stunden)
vor, letzt = [], {}
for x in sorted((x for x in S["aktionen"] if x["a"] == "vorschl" and x.get("r") == "prognose" and x.get("id")), key=lambda x: x["t"]):
    t = dt.datetime.fromtimestamp(x["t"], dt.timezone.utc)
    if t < ab or (jetzt - t).total_seconds() < 90 * 3600: continue
    if x["id"] in letzt and x["t"] - letzt[x["id"]] < 86400: continue
    letzt[x["id"]] = x["t"]; vor.append(x)
R = E.stunden_laden(a.daten, ab - dt.timedelta(days=4), {x["id"] for x in vor})
G = defaultdict(lambda: defaultdict(list)); WT = defaultdict(lambda: defaultdict(list))
for v in vor:
    reihe = R.get(v["id"], []); t0, ek = ek_von(v, reihe)
    if not ek: continue
    ziel = v.get("z") or ek * 1.1
    r24 = lauf(reihe, t0, ek, ziel, 24, "üblich"); r72 = lauf(reihe, t0, ek, ziel, 72, "üblich")
    if not (r24 and r72): continue
    if r24[1] == "ziel":
        g = "Ziel vor 24 Std."
    else:
        m = tagesmed(reihe, t0 + dt.timedelta(hours=24), 3)
        if None in m: g = "Trend unklar"
        elif m[2] < m[1] < m[0] and m[2] <= m[0] * 0.9: g = "fällt seit Tagen"
        elif m[2] >= m[1]: g = "erholt sich"
        else: g = "seitwärts/leicht runter"
    for f, r in ((24, r24), (72, r72)):
        G[g][f].append(max(-1, min(1, r[0] / ek)))
        WT[t0.astimezone(BER).strftime("%a")][f].append(max(-1, min(1, r[0] / ek)))
print(f"Teil 1 – Prognose-Fälle ({len(vor)}), Ausstieg zum üblichen Preis, Ø je Fall nach Gebühr")
print(f"{'Gruppe bei Std. 24':26s} {'Fälle':>5} {'24 Std.':>9} {'72 Std.':>9}")
for g, d in sorted(G.items()):
    print(f"{g:26s} {len(d[24]):5d} {st.mean(d[24])*100:+8.1f}% {st.mean(d[72])*100:+8.1f}%")
print("\nNach Kauftag (Berlin):")
for w in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"):
    d = WT.get(w)
    if d: print(f"  {w}: {len(d[24]):3d} Fälle  24h {st.mean(d[24])*100:+6.1f}%  72h {st.mean(d[72])*100:+6.1f}%")

# Teil 2: Markt-Wochentage
tag = defaultdict(lambda: defaultdict(list)); n_tag = defaultdict(lambda: defaultdict(float))
for d in sorted(glob.glob(os.path.join(a.daten, "20*.csv"))):
    with open(d, newline="", encoding="utf-8") as f:
        for z in csv.DictReader(f):
            vp = E.zahl(z.get("verkauf_preis_median")); vn = E.zahl(z.get("verkauf_schaetzung")) or 0
            if not vp or vn <= 0: continue
            t = dt.datetime.strptime(z["zeit_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc).astimezone(BER)
            tag[int(z["item_id"])][t.date()].append(vp); n_tag[int(z["item_id"])][t.date()] += vn
idx = defaultdict(list); menge = defaultdict(list); woche = defaultdict(lambda: defaultdict(list))
for iid, td in tag.items():
    if len(td) < 14 or sum(n_tag[iid].values()) / len(td) < 30: continue
    med = {d: st.median(v) for d, v in td.items()}; basis = st.median(med.values()); nb = st.median(n_tag[iid].values())
    for d, m in med.items():
        idx[d.strftime("%a")].append(m / basis); menge[d.strftime("%a")].append(n_tag[iid][d] / nb)
        woche[d.isocalendar()[1]][d.strftime("%a")].append(m / basis)
print(f"\nTeil 2 – Markt nach Wochentag (Items mit ≥30 Verkäufen/Tag, ≥14 Tage Daten: {sum(1 for i in tag if len(tag[i])>=14 and sum(n_tag[i].values())/len(tag[i])>=30)})")
print(f"{'Tag':5s} {'Preis vs. üblich':>17} {'Absatz vs. üblich':>18}")
for w in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"):
    print(f"{w:5s} {(math.exp(st.mean(math.log(min(3,max(1/3,x))) for x in idx[w]))-1)*100:+15.1f} % {(st.median(menge[w])-1)*100:+16.1f} %   (teurer als üblich: {sum(1 for x in idx[w] if x>1.02)/len(idx[w])*100:.0f} %, billiger: {sum(1 for x in idx[w] if x<0.98)/len(idx[w])*100:.0f} %)")
print("\nJe Kalenderwoche (Preis-Index, Median):")
for kw in sorted(woche):
    print(f"  KW{kw}: " + "  ".join(f"{w} {(math.exp(st.mean(math.log(min(3,max(1/3,x))) for x in woche[kw][w]))-1)*100:+5.1f}" for w in ("Mon","Tue","Wed","Thu","Fri","Sat","Sun") if woche[kw].get(w)))
