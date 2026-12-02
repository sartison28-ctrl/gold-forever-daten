exec(open('/tmp/judge.py').read())
import numpy as np, waechter as NEU
# Fenster nur aus Daten VOR dem ersten Prüftag
schnitt=int(H[next(h for h in range(len(H)) if tag[h]==test[0])].replace(tzinfo=dt.timezone.utc).timestamp())
ids_th={int(k) for k,v in kenn.items() if k.isdigit() and (v.get('vt') or 0)>=50}
test[:]=tage[-4:-1]; schnitt=int(H[next(h for h in range(len(H)) if tag[h]==test[0])].replace(tzinfo=dt.timezone.utc).timestamp())
reihen,jetzt=ALT.laden(ORD,ids_th,tage=25)
r_lern={k:[x for x in v if x[0]<schnitt] for k,v in reihen.items()}
th=ALT.tageshoch(r_lern,schnitt,kenn,stamm)
for fr in ('sofort','12h'):
    S={'alt (Mindestpreis)':[], 'neu (echte Verkäufe)':[]}
    for x in th:
        verk=[(u,v) for (u,_m,_q,_b,v,s) in r_lern[x['id']] if v>0 and s>0]
        b=NEU.verkaufs_block(verk)
        S['alt (Mindestpreis)']+=handel2(x['id'],fen(*x['th']),fen(*x['hh']),x['kaufBis'],x['hoch'],fr)
        vf=fen(b,(b+3)%24) if b is not None else fen(*x['hh'])
        S['neu (echte Verkäufe)']+=handel2(x['id'],fen(*x['th']),vf,x['kaufBis'],x['hoch'],fr)
    for k,v in S.items():
        g=np.array(v); print(f"Frist {fr:6s} Verk-Fenster {k:22s}: {len(g)} Käufe, Gewinn {np.mean(g>0)*100:3.0f} %, Summe {g.sum()/1e4:+6.1f}g, Verluste {(g<0).sum()} ({g[g<0].sum()/1e4:+.1f}g)")
print(len(th),"Tageshoch-Items aus Lernzeit")
