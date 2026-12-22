import os,sys,time,json,gzip,importlib.machinery,importlib.util,statistics as st
tree=sys.argv[1]; os.environ['TOKENBATON_BOARD_AUTOLABEL']='0'
L=importlib.machinery.SourceFileLoader('bw',tree+'/bin/tokenbaton-board-web'); bw=importlib.util.module_from_spec(importlib.util.spec_from_loader('bw',L)); L.exec_module(bw); b=bw.board
bw._rescan(); bw._body_build(); time.sleep(1); bw._rescan()
def T(n,f,k=7):
    r=[]
    for _ in range(k): c=time.thread_time(); v=f(); r.append((time.thread_time()-c)*1000)
    print('%7.1f ms  %s'%(st.median(r),n)); return v
ss=bw._cache; rows=[r.split('\t') for r in b.tmux('list-panes','-a','-F','#{pane_id}\t#{pane_pid}').splitlines()]; ids=[r[0] for r in rows]
T('scan() whole',b.scan); caps=T('  capture_panes (own CPU)',lambda:b.capture_panes(ids)); T('  hook_states',b.hook_states)
C=[c.rstrip('\n').split('\n') for c in caps.values()]; P=T('  unlink all',lambda:[b.unlink(c) for c in C]); T('  screen all',lambda:[b.screen(p) for p in P])
T('  runs_claude all',lambda:[b.runs_claude(r[1]) for r in rows]); T('  agent_of all',lambda:[b.agent_of(r[1]) for r in rows]); T('  chrome filter all',lambda:[[l for l in p if not l.strip() or not b.CHROME_RE.search(l)] for p in P])
T('  owner_dialog+prompt_at+input_box',lambda:[(b.owner_dialog(p),b.prompt_at(p),b.input_box(p)) for p in P])
T('_with_job all',lambda:[bw._with_job(s) for s in ss]); info,meta=bw.panes_info(),bw.meta_load()['panes']
T('_snap_build whole',lambda:bw._snap_build(ss)); se=T('  ser all',lambda:[bw.ser(s,info,meta) for s in ss]); T('    reflow all',lambda:[b.reflow(s.body) for s in ss]); T('  dumps',lambda:json.dumps(se,ensure_ascii=False)); T('  recent_dirs',lambda:bw.recent_dirs(info)); T('  sendq_of',lambda:[bw.sendq_of(s.id) for s in ss])
for n in 'cop_tasks_public ws_stamp auto_stamp goals_public sketch_stamp art_stamp ght_stamp watches_public trackers_public asks_public decisions_public dec_stamp pcop_public ui_version https_url'.split(): T('build: '+n,getattr(bw,n))
raw=bw._body['raw']; print('body KB',len(raw)//1024,'sessions KB',len(json.dumps(se))//1024)
for l in (1,3,5): g=T('gzip level %d'%l,lambda:gzip.compress(raw,l)); print('      ',len(g)//1024,'KB')
