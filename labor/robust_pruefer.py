import sys; sys.argv=['x']; sys.path.insert(0,'.')
exec(open('labor/robust_vergleich.py').read().split("th_a, zy_a = bewerten")[0])
import numpy as np
def handel2(iid, kf, vf, kaufBis, ziel, frist):
    i=L.get(iid); kp=np.fmax(A[i,:,F['p10']],A[i,:,F['min']]*1.02); b5=A[i,:,F['stueck_bis_5pct']]
    vs,vp,mn=A[i,:,F['verkauf_schaetzung']],A[i,:,F['verkauf_preis_median']],A[i,:,F['min']]
    erg=[]
    for d in test:
        idx=[h for h in np.where((tag==d)&np.isin(hb,kf))[0] if np.isfinite(kp[h]) and kp[h]<=kaufBis]
        if not idx: continue
        h0=idx[0]; n=int(min(150000/kp[h0],max(1,np.nan_to_num(b5[h0],nan=1)))); rest,erl=n,0.0
        imFen=False; ende=None; fenster_gesehen=0
        h=h0+1
        while h<len(H) and rest>0:
            inw=hb[h] in vf
            if inw: imFen=True
            if imFen and not inw and ende is None: ende=h; fenster_gesehen+=1
            if inw and vs[h]>0 and np.isfinite(vp[h]) and vp[h]>=ziel:
                m=min(rest,max(1,int(vs[h]*0.25))); rest-=m; erl+=m*ziel*0.95
            if ende is not None and rest>0:
                if frist=='sofort':
                    # zum Marktpreis: so schnell der Markt abnimmt, zum Mindestpreis
                    if vs[h]>0 and np.isfinite(mn[h]): m=min(rest,max(1,int(vs[h]*0.25))); rest-=m; erl+=m*mn[h]*0.99*0.95
                elif frist=='12h':
                    fut=vp[ende:min(ende+12,len(H))][(vs[ende:min(ende+12,len(H))]>0)]; fut=fut[np.isfinite(fut)]
                    erl+=rest*(float(np.median(fut)) if len(fut) else kp[h0]*0.8)*0.95; rest=0
                elif frist=='naechstes':
                    if fenster_gesehen>=2 or h-h0>48:
                        if vs[h]>0 and np.isfinite(mn[h]): m=min(rest,max(1,int(vs[h]*0.25))); rest-=m; erl+=m*mn[h]*0.99*0.95
                    else:
                        ende=None; imFen=False   # zweites Fenster abwarten
            h+=1
        erg.append(erl-n*kp[h0]+(rest*kp[h0]*0.5 if rest else 0))
    return erg
