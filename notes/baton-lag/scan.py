# scan + build cost on a private copy of baton's state, against the real tmux and /proc (read only). own CPU, children's CPU, wall, spawns
import os,sys,time,resource,subprocess,importlib.machinery,importlib.util,collections,statistics as st,cProfile,pstats,io,json
tree=sys.argv[1]; N=int(sys.argv[2]) if len(sys.argv)>2 else 8
os.environ['TOKENBATON_BOARD_AUTOLABEL']='0'
L=importlib.machinery.SourceFileLoader('bw',tree+'/bin/tokenbaton-board-web'); bw=importlib.util.module_from_spec(importlib.util.spec_from_loader('bw',L)); L.exec_module(bw)
assert bw.ACC==os.environ['TOKENBATON_HOME'],bw.ACC
sp=collections.Counter(); P=subprocess.Popen.__init__
def init(self,a,*r,**k): sp[' '.join(map(str,a[:1] if a[0]!='tmux' else [x for x in a[:6] if not str(x).startswith('-') and 'sock' not in str(x)][:2]))]+=1; return P(self,a,*r,**k)
subprocess.Popen.__init__=init
def ch(): r=resource.getrusage(resource.RUSAGE_CHILDREN); return r.ru_utime+r.ru_stime
rows=[]; pr=cProfile.Profile() if '-p' in sys.argv else None
for i in range(N+1):
    sp0=sum(sp.values()); 
    if i==1: sp.clear(); sp0=0
    if i and pr: pr.enable()
    w,c,k=time.time(),time.process_time(),ch(); ss=bw._rescan(); w1,c1=time.time(),time.process_time(); bw._body_build(); w2,c2=time.time(),time.process_time()
    if i and pr: pr.disable()
    r=(c1-c,c2-c1,ch()-k,w1-w,w2-w1,sum(sp.values())-sp0)
    if i==0: print('cold: scan cpu %.0f ms, build cpu %.0f, children %.0f, wall %.0f+%.0f, spawns %d'%tuple(x*1000 if j<5 else x for j,x in enumerate(r)))
    else: rows.append(r)
    time.sleep(2)
m=[st.median(x) for x in zip(*rows)]
print('sessions',len(ss),'load %.0f'%os.getloadavg()[0],'| warm median of %d: scan cpu %.0f ms, build cpu %.0f ms, children cpu %.0f ms | wall scan %.0f, build %.0f ms | spawns %.0f'%(N,*(x*1000 for x in m[:5]),m[5]))
print('spawns per scan',{k:round(v/N,1) for k,v in sp.most_common(12)})
if pr:
    s=io.StringIO(); p=pstats.Stats(pr,stream=s); p.sort_stats('cumtime').print_stats(75); print('\n'.join(l.replace(tree,'')[:150] for l in s.getvalue().splitlines()[4:]))
