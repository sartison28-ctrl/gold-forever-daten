"""#148: Prognose-Kern-Kalibrierung (prognose.py PAR) mit Zeitlimit 24/12 gegen 72/72 (wie Addon 3.1.6)."""
import sys, os, time
sys.path.insert(0, '.')
import prognose as P
t=time.time()
H, ids, A = P.laden('daten/113', max_tage=21)
sel = P.auswahl(A); A = A[sel]; ids = ids[sel]
M = P.merkmale(H, A); n = len(H)
print("laden+merkmale", round(time.time()-t), "s, items", len(ids), "stunden", n)
for zeit, neu in ((24, 12), (72, 72)):
    par = dict(P.PAR, zeit=zeit, neu_ab=neu)
    kal = P.kalibrieren(A, M, 0, n, par)
    pos = sum(1 for i in range(len(ids)) if P.einsatz_anteil(*P.bewerten(i, kal)[:2]) > 0 and i in kal["stat"])
    print(f"zeit {zeit} neu_ab {neu}: Fälle {kal['n']}, Gewinn-Ausstieg {kal['g_p']*100:.0f} %, Ø Rendite {kal['g_r']*100:+.1f} %, Items mit Einsatz>0 (mit Fällen) {pos} von {len(kal['stat'])}")
    arten = {}
    for s in kal["stat"].values():
        for a, r in s: arten.setdefault(a, []).append(r)
    print("   ", {a: (len(v), round(sum(v)/len(v)*100, 1)) for a, v in arten.items()})
