import subprocess,time,os,collections,importlib.machinery,importlib.util,sys
os.environ['TOKENBATON_BOARD_AUTOLABEL']='0'
def load(n,t):
    L=importlib.machinery.SourceFileLoader(n,t+'/bin/tokenbaton-board'); m=importlib.util.module_from_spec(importlib.util.spec_from_loader(n,L)); L.exec_module(m); return m
new=load('n',os.getcwd()); old=load('o',sys.argv[1])
pid=subprocess.run(['tmux','display-message','-p','#{pid}'],capture_output=True,text=True).stdout.strip()
def cpu(): f=open(f'/proc/{pid}/schedstat').read().split(); return int(f[0])/1e6
def srv(n,f,k=15):
    base0=cpu(); time.sleep(1.5); idle=(cpu()-base0)/1.5; t=time.time(); c=cpu()
    for _ in range(k): f()
    d=time.time()-t; print('%-44s tmux server %.1f ms each, wall %.0f ms'%(n,(cpu()-c-idle*d)/k,d/k*1000))
srv('look with history_bytes',lambda:new.look())
hb=new.PANE_KEY; new.PANE_KEY=hb.replace(' #{history_bytes}',''); srv('look without',lambda:new.look())
ids=[r[1] for r in new.look()['P']]
def old_all():
    old.tmux('list-sessions','-F','x'); old.tmux('list-panes','-a','-F','#{pane_id}\t#{window_index}.#{pane_index}\t#{b:pane_current_path}\t#{pane_pid}'); old.capture_panes(ids)
    for _ in range(3): old.tmux('list-panes','-a','-F',new.INFO_FMT)
    old.tmux('list-clients','-F',new.CLIENT_FMT); old.tmux('list-sessions','-F','#{session_name}')
srv('everything an old scan+build asked',old_all,6); srv('a new scan',lambda:new.scan())
new.PANE_KEY=hb; odd=collections.Counter()
for i in range(120):
    for r in (new.look() or {'P':[]})['P']: odd[len(r)]+=1
print('row lengths with history_bytes',dict(odd))
