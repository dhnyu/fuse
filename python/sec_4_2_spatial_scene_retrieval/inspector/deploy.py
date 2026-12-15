#!/usr/bin/env python
"""Deploy a UI-validated static viewer on the identified service; retain tunnel.
Automatic rollback restores the exact previous origin command if health fails.
"""
import argparse,subprocess,shlex,json,time,re,datetime
from pathlib import Path
from urllib.request import urlopen
from build import STUDY,LEGACY,REPO,sha,read,write

def pane(session):
 pids=subprocess.check_output(['tmux','list-panes','-t',session,'-F','#{pane_pid}'],text=True).split();assert len(pids)==1
 pid=int(pids[0]);proc=Path(f'/proc/{pid}');return dict(pid=pid,command=proc.joinpath('cmdline').read_bytes().decode().strip('\0').split('\0'),cwd=str(proc.joinpath('cwd').resolve()),log=str(proc.joinpath('fd/1').resolve()))
def start(command,log):subprocess.run(['tmux','new-session','-d','-s','s10-composite-c','exec '+shlex.join(command)+' > '+shlex.quote(str(log))+' 2>&1'],check=True)
def health(root):
 last=None
 for _ in range(120):
  try:
   with urlopen('http://127.0.0.1:18773/',timeout=3) as r:assert r.read()==(root/'index.html').read_bytes()
   return
  except Exception as e:last=e;time.sleep(.5)
 raise RuntimeError(f'Origin did not become healthy: {last}')
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--validation',type=Path,required=True);args=p.parse_args();root=args.root.resolve();v=read(args.validation);assert v['status']=='PASS' and Path(v['root']).resolve()==root
 receipt=read(root/'build_receipt.json');assert receipt['validated_retrieval_rows']==1800000
 if receipt.get('publication_kind') in ['audited_poi_incremental','svg_color_incremental','percentile_incremental']:
  assert v['receipt_sha256']==sha(root/'build_receipt.json') and v['generation']==receipt['generation']
  assert v['pilot'] is False and v['graph_population']==9000
  if receipt['publication_kind']=='percentile_incremental':
   assert v['percentile_gate'] is True and v['percentile_record_count']==receipt['percentile_record_count']==540000
  else:assert receipt['regenerated_graph_count']==9000
  assert all(v.get(k) is True for k in ['implementation_gate','presentation_gate','scientific_gate'])
 for rel,digest in receipt['outputs'].items():assert sha(root/rel)==digest,rel
 legacy_receipt=read(LEGACY/'viewer_receipt.json')
 for rel,digest in legacy_receipt['files'].items():assert sha(LEGACY/rel)==digest,rel
 before=pane('s10-composite-c');tunnel=pane('s10-composite-c-share');assert any(Path(x).name=='cloudflared' for x in tunnel['command']) and 'http://127.0.0.1:18773' in tunnel['command']
 assert str(REPO/'scripts/serve_viewer_hub_fast.py') in before['command'] and '18773' in before['command'];old_root=Path(before['command'][before['command'].index('--root')+1]);assert old_root==LEGACY or old_root.parent in (STUDY,Path('/mnt/hdd002/dhnyu/fusedata/experiments/ablation5_20261116'))
 if receipt.get('publication_kind') in ['audited_poi_incremental','svg_color_incremental','percentile_incremental'] and old_root!=root:
  assert old_root.resolve()==Path(receipt['parent']).resolve(), 'Active parent changed since validation'
  assert sha(old_root/'build_receipt.json')==receipt['parent_receipt_sha256']
 listener=subprocess.check_output(['ss','-H','-ltnp','sport = :18773'],text=True);assert f'pid={before["pid"]},' in listener and '127.0.0.1:18773' in listener
 if old_root==root:health(root);print('Already deployed and healthy');return
 stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S');out=STUDY/f'viewer_deployment_{stamp}';out.mkdir();write(out/'before.json',{'origin':before,'tunnel':tunnel,'new_root':str(root),'validation':str(args.validation),'validation_sha256':sha(args.validation),'receipt_sha256':sha(root/'build_receipt.json')})
 command=before['command'].copy();command[command.index('--root')+1]=str(root);log=REPO/'logs'/f'{stamp}_retrieval10_service.log'
 subprocess.run(['tmux','kill-session','-t','s10-composite-c'],check=True)
 try:
  start(command,log);health(root);after=pane('s10-composite-c');assert after['command']==command and pane('s10-composite-c-share')==tunnel
 except Exception:
  if subprocess.run(['tmux','has-session','-t','s10-composite-c'],capture_output=True).returncode==0:
   current=pane('s10-composite-c');assert current['command']==command;subprocess.run(['tmux','kill-session','-t','s10-composite-c'],check=True)
  start(before['command'],REPO/'logs'/f'{stamp}_retrieval10_rollback.log');health(old_root);write(out/'rollback.json',{'status':'ROLLED_BACK'});raise
 urls=re.findall(r'https://[a-zA-Z0-9-]+\.trycloudflare\.com',Path(tunnel['log']).read_text());url=urls[-1] if urls else None
 for rel,digest in legacy_receipt['files'].items():assert sha(LEGACY/rel)==digest
 write(out/'deployment.json',{'status':'PASS','origin':after,'tunnel':tunnel,'public_url':url,'legacy_url':url+'/legacy/' if url else None,'root':str(root),'validation':str(args.validation),'rollback_command':before['command'],'unchanged_legacy_files':legacy_receipt['files'],'log':str(log)})
 print(json.dumps({'receipt':str(out/'deployment.json'),'url':url,'origin_pid':after['pid'],'tunnel_pid':tunnel['pid']}))
if __name__=='__main__':main()
