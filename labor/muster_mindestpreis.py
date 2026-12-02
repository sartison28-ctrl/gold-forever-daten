import sys, json, datetime as dt, numpy as np, warnings; warnings.simplefilter("ignore")
sys.path.insert(0,'.'); import prognose as PG, fokus as FK
H,ids,A=PG.laden('daten/113'); F=PG.F; L={int(x):i for i,x in enumerate(ids)}
st=json.load(open('daten/113/basis/stamm.json')); w=json.load(open('daten/113/waechter.json'))
lok=[t.replace(tzinfo=dt.timezone.utc).astimezone(FK.BERLIN) for t in H]
hb=np.array([t.hour for t in lok]); tag=np.array([t.strftime('%Y-%m-%d') for t in lok]); tage=sorted(set(tag))
wd=np.array([t.weekday() for t in lok])
def fen(a,b): return [(a+k)%24 for k in range(((b-a)%24) or 24)]
def profil(i, feld):
    p=A[i,:,F[feld]].astype(float); rel=np.full(len(p),np.nan)
    for d in tage:
        m=tag==d
        if np.isfinite(p[m]).sum()>=4: rel[m]=p[m]/np.nanmedian(p[m])
    return rel
def pruef(i, tief, hoch):
    out={}
    for feld in ('min','p25'):
        rel=profil(i,feld)
        out[feld]=(np.nanmean(rel[np.isin(hb,tief)]), np.nanmean(rel[np.isin(hb,hoch)]))
    # echte Verkäufe: Median-Verkaufspreis je Fenster relativ
    vp=A[i,:,F['verkauf_preis_median']].astype(float); vs=A[i,:,F['verkauf_schaetzung']].astype(float)
    vp[~(vs>0)]=np.nan
    rel=np.full(len(vp),np.nan)
    for d in tage:
        m=tag==d
        if np.isfinite(vp[m]).sum()>=4: rel[m]=vp[m]/np.nanmedian(vp[m])
    out['vk']=(np.nanmean(rel[np.isin(hb,tief)]), np.nanmean(rel[np.isin(hb,hoch)]))
    return out
def urteil(o):
    t,h=o['p25']; tv,hv=o['vk']
    if not (np.isfinite(t) and np.isfinite(h)): return 'keine Daten'
    if h < t: return 'VERTAUSCHT'
    if h - t < 0.03: return 'kaum Unterschied'
    if np.isfinite(hv) and np.isfinite(tv) and hv < tv: return 'p25 ok, Verkäufe widersprechen'
    return 'ok'
from collections import Counter
for name, liste, kt, vt in (('Tageshoch', w['tageshoch'], 'th', 'hh'), ('Zyklen', w['zyklen'], 'kh', 'vh')):
    c=Counter(); zeilen=[]
    for x in liste:
        i=L.get(x['id'])
        if i is None: c['nicht in Daten']+=1; continue
        o=pruef(i, fen(*x[kt]), fen(*x[vt])); u=urteil(o); c[u]+=1
        zeilen.append((u, st.get(str(x['id']),{}).get('n',x['id']), x[kt], x[vt], o, x.get('quote')))
    print(f"\n=== {name}: {len(liste)} Items · " + " · ".join(f"{k} {v}" for k,v in c.most_common()))
    for u,n,k,v,o,q in sorted(zeilen, key=lambda z:(z[0]!='VERTAUSCHT', z[0])):
        if u!='ok':
            print(f"  {u:30s} {n[:26]:26s} Kauf {k[0]:02d}-{k[1]:02d} Verk {v[0]:02d}-{v[1]:02d} | Mindestpreis {o['min'][0]*100:4.0f}%→{o['min'][1]*100:4.0f}% | p25 {o['p25'][0]*100:4.0f}%→{o['p25'][1]*100:4.0f}% | Verkäufe {o['vk'][0]*100:4.0f}%→{o['vk'][1]*100:4.0f}% | Quote {q}")
# Wochen-Rhythmus
print("\n=== Wochen-Rhythmus:", len(w['rhythmus']))
for x in w['rhythmus']:
    i=L.get(x['id'])
    if i is None: continue
    for feld in ('min','p25'):
        p=A[i,:,F[feld]].astype(float); we=np.nanmedian(p[wd>=5]); wt=np.nanmedian(p[wd<5])
        if feld=='min': mw=(wt,we)
        else: pw=(wt,we)
    billig='we' if pw[1]<pw[0] else 'wt'
    print(f"  {st.get(str(x['id']),{}).get('n','?')[:26]:26s} Quelle: billig {x['billig']} | p25 Werktag {pw[0]:.0f} Wochenende {pw[1]:.0f} -> billig {billig} {'OK' if billig==x['billig'] else 'WIDERSPRUCH'}")
