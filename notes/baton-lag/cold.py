# first page load after a cold start, on a private copy: own unit, port (loopback), tmux server and state; nothing in it can act
import http.client,json,os,shutil,subprocess,sys,threading,time
S,label,tree,port=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]); H=f'{S}/st-{label}'; U=f'baton-coldcopy-{label}'; SOCK=f'coldcopy-{label}'
sh=lambda *a:subprocess.run(a,capture_output=True,text=True)
shutil.rmtree(H,ignore_errors=True); os.makedirs(H,mode=0o700)
sh('rsync','-a','--exclude','usage','--exclude','backups','--exclude','baton-uploads','--exclude','static-cache','--exclude','copilot/history','--exclude','go.*','--exclude','panes/*',os.path.expanduser('~/.claude-accounts')+'/',H+'/')
def put(f,v): json.dump(v,open(f'{H}/{f}','w'))
def ed(f,**k):
    try: d=json.load(open(f'{H}/{f}'))
    except Exception: d={}
    put(f,{**d,**k})
put('baton-sendq.json',{}); ed('copilot/auto.json',wake=False,paused=True); ed('copilot/autoapprove.json',on=False)
put('copilot/watches.json',{'seq':0,'watches':[]}); put('copilot/goals.json',{'seq':0,'goals':[]}); put('baton-cop-tasks.json',[])
open(f'{H}/board-web.token','w').write('coldcopy-token-0123456789abcdef'); os.chmod(f'{H}/board-web.token',0o600)
open(f'{tree}/bin/tokenbaton-usage','w').write('#!/bin/sh\nexec sleep 100000\n')      # no scan of every transcript
# the conversations as they are now: the real copilots go on writing theirs during the test
import glob
os.makedirs(H+'/test-transcripts')
for f in glob.glob(H+'/copilot/state.json')+glob.glob(H+'/copilot/p/*/state.json'):
    sid=json.load(open(f)).get('sid')
    for t in glob.glob(os.path.expanduser(f'~/.claude*/projects/*/{sid}.jsonl'))[:1]: shutil.copy2(t,f'{H}/test-transcripts/{sid}.jsonl')
sh('tmux','-L',SOCK,'-f','/dev/null','new-session','-d','-s','t','sleep 100000')
def start():
    r=sh('systemd-run','--user','--unit='+U,'--collect','--quiet','-p','CPUWeight=500',*sum((['-E',e] for e in [f'TOKENBATON_HOME={H}','TOKENBATON_BOARD_TEST=1',f'TOKENBATON_TMUX_SOCKET={SOCK}','TOKENBATON_BOARD_AUTOLABEL=0','TOKENBATON_TRACK_GH=0','TOKENBATON_ASKS_LOOP=0','TOKENBATON_LIMIT_MOVE=0','BATON_STT_AUTOFETCH=0','TOKENBATON_COP_FAKE=/bin/false','PATH='+os.environ['PATH']]),[]),f'{tree}/bin/tokenbaton-board-web','--bind','127.0.0.1','--port',str(port)); assert r.returncode==0,r.stderr
    t=time.time()
    while time.time()-t<90:
        try: c=http.client.HTTPConnection('127.0.0.1',port,timeout=2); c.connect(); c.close(); return
        except OSError: time.sleep(.05)
    raise SystemExit('never came up')
def stop():
    sh('systemctl','--user','stop',U)
    while sh('systemctl','--user','is-active',U).stdout.strip() in('active','deactivating'): time.sleep(.2)
PART={}
def get(p):
    t=time.time(); c=http.client.HTTPConnection('127.0.0.1',port,timeout=120); c.request('GET',p,headers={'Cookie':'bt=coldcopy-token-0123456789abcdef','Accept-Encoding':'gzip, deflate, br, zstd'}); r=c.getresponse(); b=r.read(); PART[p]=b'"partial": true' in (__import__('gzip').decompress(b) if r.getheader('Content-Encoding')=='gzip' else __import__('subprocess').run(['zstd','-dc'],input=b,capture_output=True).stdout if r.getheader('Content-Encoding')=='zstd' else b); return r.status,time.time()-t,len(b)
try:
    start(); assert get('/')[0]==200; get('/api/copilot/history'); t=time.time()      # an ordinary run first, as before any restart
    while time.time()-t<100 and label!='before' and len([f for f in (os.listdir(H+'/copilot/history') if os.path.isdir(H+'/copilot/history') else []) if f.endswith('.json')])<5: time.sleep(2)
    if label=='before': time.sleep(50)
    for i in (1,2,3):
        stop(); time.sleep(2); start(); pg=get('/'); ps=['/api/sessions','/api/copilot/history','/api/copilot/questions','/api/copilot/auto','/api/copilot/aa']; out={}
        th=[threading.Thread(target=lambda p=p:out.__setitem__(p,get(p))) for p in ps]; [x.start() for x in th]; [x.join() for x in th]
        chat=max(out[p][1] for p in ps if p!='/api/copilot/aa' or label=='before')      # before, the page held the chat back until /aa too
        print(f"{label} {i}: load {os.getloadavg()[0]:.0f} | page {pg[1]:.2f} s ({pg[0]}, {pg[2]//1024} KB) | chat shows after page + {chat:.2f} s = {pg[1]+chat:.2f} s |",' '.join(f"{p.split('/')[-1]}={v[1]:.2f}({v[0]})" for p,v in out.items()),flush=True); print('      kept copy served:',PART['/api/copilot/history'],flush=True); time.sleep(4)
finally:
    stop(); sh('tmux','-L',SOCK,'kill-server'); shutil.rmtree(H,ignore_errors=True)
