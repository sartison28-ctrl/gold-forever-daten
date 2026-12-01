import sys, pickle, collections; sys.path.insert(0,'.')
import numpy as np
exec(open('labor/drei_bereiche.py').read().split("if __name__ == '__main__':")[0])
T=pickle.load(open('/tmp/gf_drei_trades.pkl','rb'))
t=T['flip']
noch=[0,0,0]
for x in t:
    i,h=x['i'],x['h']
    noch[0]+=1
    if h+1<=ENDE and np.isfinite(MN[i,h+1]) and MN[i,h+1]<=MN[i,h]*1.03: noch[1]+=1
    if h+1<=ENDE and np.isfinite(MN[i,h+1]) and MN[i,h+1]<=P25[i,h]*0.70: noch[2]+=1
print(f"Flip-Signale {noch[0]}: 1 Std. später Preis noch ≤ +3 %: {noch[1]/noch[0]:.0%} · noch ≤ 70 % p25: {noch[2]/noch[0]:.0%}")
# Gewinn, wenn erst 1 Std. später gekauft wird (nur wenn dann noch billig; Kauf zum dann gültigen Preis)
g=[];
for x in t:
    i,h=x['i'],x['h']+1
    if h>=ENDE-1 or not np.isfinite(MN[i,h]) or MN[i,h]>P25[i,h-1]*0.70: continue
    vk7=VPM[i,max(0,h-168):h+1]; vk7=vk7[np.isfinite(vk7)]
    ziel=min(P25[i,h-1]*0.97, float(np.median(vk7))*1.15); kauf=MN[i,h]*1.025
    n=int(min(np.nan_to_num(B5[i,h],nan=0), 300000/kauf))
    if n<1: continue
    erl,he,rest=verkaufe(i,h,n,ziel,6)
    g.append(erl-n*kauf+rest*kauf*0.5)
g=np.array(g); print(f"eine Stunde später gekauft: {len(g)} Trades, Treffer {np.mean(g>0):.0%}, Median {np.median(g)/100:.1f}s, Summe {g.sum()/1e4:+.1f}g")
by=collections.defaultdict(float); cnt=collections.Counter()
for x in t: by[int(ids[x['i']])]+=x['g']; cnt[int(ids[x['i']])]+=1
top=sorted(by.items(), key=lambda z:-z[1])
s=sum(by.values()); print(f"Summe {s/1e4:.0f}g aus {len(by)} Items; Top 10 bringen {sum(v for _,v in top[:10])/s:.0%}")
for k,v in top[:12]: print(f"  {st[str(k)]['n'][:30]:30s} {cnt[k]:3d} Trades {v/1e4:+6.1f}g")
for k,v in top[-5:]: print(f"  {st[str(k)]['n'][:30]:30s} {cnt[k]:3d} Trades {v/1e4:+6.1f}g")
