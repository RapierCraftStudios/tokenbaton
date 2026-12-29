#!/usr/bin/env python3
"""The freeze report's page, from the watchdog logs of the two long runs on Legion (run.ps1 soak-before and soak-off).
   report.py <report dir>           while they run: their live logs, marked interim
   report.py <report dir> --final   once they ended: the copies in baton-freeze\\runs
   … --final --after soak-page      "after" = the page fix alone, accessibility on (default soak-off: with the setting off)
extra.json in the report dir fills two sections: {"aria": html of the page-fix-only run, "snap": html on the heap snapshots}"""
import json,os,sys,subprocess,collections,datetime as dt
H=os.path.dirname(os.path.realpath(__file__))+'/'; O=os.path.join(os.path.expanduser(sys.argv[1]),''); FINAL='--final' in sys.argv; AFTER=sys.argv[sys.argv.index('--after')+1] if '--after' in sys.argv else 'soak-off'; os.makedirs(O+'evidence',exist_ok=True)
def load(w):
    sys.exit('the logs are on Legion, which is off limits (owner, 2026-12-29)')
    b=subprocess.run(['ssh','-o','LogLevel=ERROR','legion',f'type {w}'],capture_output=True).stdout.decode('utf8','replace')
    return [json.loads(l) for l in b.splitlines() if l.startswith('{')]
def summ(E):
    T=lambda e:dt.datetime.fromisoformat(e['t'].replace('Z','+00:00')).timestamp()
    st=[e for e in E if e['e']=='start'][-1]; t0=T(st); E=[e for e in E if T(e)>=t0]
    caps=[T(e) for e in E if e['e']=='capture' and any('heap-' in f for f in e.get('files',[]))]
    own=lambda e:any(abs(T(e)-c)<1.5 for c in caps)              # the run's own heap snapshots hold the thread while they write
    ends=[e for e in E if e['e']=='end' and e['ms']>200 and T(e)-t0<=7200]; mine=[e for e in ends if own(e)]; b=[e for e in ends if not own(e)]
    mem=[(e['up']/60,next(p['priv'] for p in e['procs'] if p['type']=='Browser')) for e in E if e['e']=='stat' and e['up']<=7210]
    perm=collections.Counter()
    for e in b: perm[int((T(e)-t0)//60)]+=e['ms']/1000
    last=mem[-1][0] if mem else 0
    return dict(n=len(b),worst=max([e['ms'] for e in b],default=0),tot=sum(e['ms'] for e in b)/1000,over3=sum(e['ms']>=3000 for e in b),own=[e['ms'] for e in mine],mem=mem,per=[round(perm[i],2) for i in range(int(last)+1)],mins=last,ver=st['ver'])
src=dict(before=r'%APPDATA%\baton-old\diag\diag.jsonl',after=r'%APPDATA%\baton\diag\diag.jsonl')
if FINAL: src=dict(before=r'baton-freeze\runs\soak-before\diag.jsonl',after='baton-freeze\\runs\\'+AFTER+'\\diag.jsonl')
R={}
for k,w in src.items():
    E=load(w)
    if not any(e['e']=='start' for e in E): sys.exit(f'no log for {k} at {w} on legion')
    R[k]=summ(E); open(O+f'evidence/diag-{k}.jsonl','w').write('\n'.join(json.dumps(e) for e in E))
extra=json.load(open(O+'extra.json')) if os.path.exists(O+'extra.json') else {}
B,A=R['before'],R['after']; done=FINAL
m=lambda r,i:r['mem'][i][1] if r['mem'] else 0
span=min(B['mins'],A['mins'])
print({k:{x:v[x] for x in('n','worst','tot','over3','own','mins')}|{'mem0':m(v,1 if len(v['mem'])>1 else 0),'mem1':m(v,-1),'memmax':max(x[1] for x in v['mem'])} for k,v in R.items()})
tpl=open(H+'report.tpl.html').read()
row=lambda *c:'<tr>'+''.join(f'<td>{x}</td>' for x in c)+'</tr>'
tbl=''.join([row('Blocks over 200 ms',f"{B['n']:,}",f"{A['n']:,}"),row('Longest block',f"{B['worst']/1000:.1f} s",f"{A['worst']/1000:.1f} s" if A['n'] else 'none over 200 ms'),row('Blocks of 3 s or more',B['over3'],A['over3']),row('Time blocked',f"{B['tot']/60:.1f} min",f"{A['tot']:.0f} s"),
 row('Main process memory, first minute → last',f"{m(B,1)} → {m(B,-1)} MB (peak {max(x[1] for x in B['mem'])})",f"{m(A,1)} → {m(A,-1)} MB (peak {max(x[1] for x in A['mem'])})"),row('Minutes measured',f"{B['mins']:.0f}",f"{A['mins']:.0f}")])
tpl=tpl.replace('@@AFTER@@','the page fix plus the app setting <code>"accessibility": "off"</code>' if AFTER=='soak-off' else 'the page fix alone, with accessibility on, run after "before" and not beside it').replace('@@STATUS@@','' if done else f'<p class="note"><b>Interim.</b> The 2-hour run is still going ({span:.0f} minutes in). The numbers below are what it has so far.</p>').replace('@@TABLE@@',tbl).replace('@@DATA@@',json.dumps(dict(before=B,after=A))).replace('@@ARIA@@',extra.get('aria','<p>The page fix on its own, without the setting, is measured after the 2-hour run.</p>')).replace('@@SNAP@@',extra.get('snap',''))
open(O+'index.html','w').write(tpl)
