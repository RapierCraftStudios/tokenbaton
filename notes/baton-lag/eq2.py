import os,sys,time,importlib.machinery,importlib.util,collections
os.environ['TOKENBATON_BOARD_AUTOLABEL']='0'
def load(n,t):
    L=importlib.machinery.SourceFileLoader(n,t+'/bin/tokenbaton-board-web'); m=importlib.util.module_from_spec(importlib.util.spec_from_loader(n,L)); L.exec_module(m); return m
o,w=load('o',sys.argv[1]),load('w',sys.argv[2]); D=lambda ss:{s.id:dict(s.__dict__) for s in ss}
w.board._calm=o.board._calm; w.board._asked=o.board._asked; C=collections.Counter(); ex=[]; n=0
for i in range(9):
    # the new one sandwiched twice, so a pane that is really changing shows it
    a=D(o.board.scan()); x=D(w.board.scan()); b=D(o.board.scan()); y=D(w.board.scan()); c=D(o.board.scan())
    for p in a:
        if not(p in b and p in c and p in x and a[p]==b[p]==c[p]): continue
        n+=1
        if x[p]!=a[p]:
            f=[k for k in a[p] if a[p][k]!=x[p].get(k)]; C[(p,tuple(f),'same capture' if w.board._caps[p].same else 'fresh')]+=1
            for k in f[:1]: 
                u,v=a[p][k],x[p].get(k)
                if isinstance(u,list): d=[(q,r) for q,r in zip(u,v) if q!=r][:1]; ex.append((p,k,len(u),len(v),str(d)[:160]))
                else: ex.append((p,k,str(u)[:80],str(v)[:80]))
    time.sleep(1)
print('compared',n,dict(C)); print(*ex[:8],sep='\n')
