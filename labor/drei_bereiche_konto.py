import sys, os, pickle; sys.path.insert(0,'.')
import numpy as np
exec(open('labor/drei_bereiche.py').read().split("if __name__ == '__main__':")[0])
VT = np.nanmean(VS[:, -168:], axis=1) * 24
p='/tmp/gf_drei_trades.pkl'
if os.path.exists(p): T=pickle.load(open(p,'rb'))
else:
    T={'flip':[x for x in flip(0.70,0.97,6,5000,budget=300000) if VT[x['i']]>=300],
       'prog24':[x for x in halten(24,budget=300000) if VT[x['i']]>=300],
       'prog72':[x for x in halten(72,budget=300000) if VT[x['i']]>=300],
       'rhyt':rhythmus(1.08,24)}
    pickle.dump(T,open(p,'wb'))
def konto(gold, anteile, k_tag, quellen):
    ev=[]
    for b,q in quellen.items():
        for x in T[q]: ev.append((x['h'],b,x))
    ev.sort(key=lambda z:z[0])
    frei={b:gold*a for b,a in anteile.items()}; offen=[]; tag={}; erg={b:[0,0.0,0] for b in anteile}
    for h,b,x in ev:
        for o in [o for o in offen if o[0]<=h]:
            frei[o[1]]+=o[2]; offen.remove(o)
        d=h//24
        if tag.get(d,0)>=k_tag: continue
        f=min(1.0, frei[b]/max(x['e'],1))
        if f<0.3: continue
        e,g=x['e']*f,x['g']*f
        frei[b]-=e; offen.append((h+max(x['d'],1),b,e+g)); tag[d]=tag.get(d,0)+1
        erg[b][0]+=1; erg[b][1]+=g; erg[b][2]+= g<0
    tage=(ENDE-TEST_AB)/24
    s=sum(v[1] for v in erg.values())
    return f"Gewinn {s/1e4:+6.1f}g in {tage:.1f} Tagen ({s/1e4/tage:+.1f}g/Tag) | " + " · ".join(f"{b}: {v[0]} Käufe {v[1]/1e4:+.1f}g ({v[2]} Verl.)" for b,v in erg.items())
G=800000
print("Gold 80g, Käufe je Tag begrenzt; Bereich bekommt festen Gold-Anteil")
for k in (10,20,40):
    print(f"\n-- höchstens {k} Käufe/Tag")
    print("  nur Flip 100 %          ", konto(G,{'Flip':1.0},k,{'Flip':'flip'}))
    print("  nur Rhythmus 100 %      ", konto(G,{'Rhythmus':1.0},k,{'Rhythmus':'rhyt'}))
    print("  nur Prognose 24h 100 %  ", konto(G,{'Prog':1.0},k,{'Prog':'prog24'}))
    print("  nur Prognose 72h 100 %  ", konto(G,{'Prog':1.0},k,{'Prog':'prog72'}))
    print("  Flip 30 / Rhythmus 40 / Prog24 30", konto(G,{'Flip':.3,'Rhythmus':.4,'Prog':.3},k,{'Flip':'flip','Rhythmus':'rhyt','Prog':'prog24'}))
    print("  Flip 40 / Rhythmus 30 / Prog24 30", konto(G,{'Flip':.4,'Rhythmus':.3,'Prog':.3},k,{'Flip':'flip','Rhythmus':'rhyt','Prog':'prog24'}))
    print("  Flip 30 / Rhythmus 40 / Prog72 30", konto(G,{'Flip':.3,'Rhythmus':.4,'Prog':.3},k,{'Flip':'flip','Rhythmus':'rhyt','Prog':'prog72'}))
