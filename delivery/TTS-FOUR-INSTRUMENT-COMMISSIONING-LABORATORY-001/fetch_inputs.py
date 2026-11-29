"""Fetch the seven original archives. No device I/O. Requires authenticated gh CLI."""
import hashlib,json,pathlib,subprocess,sys
ROOT=pathlib.Path(__file__).resolve().parent
M=json.loads((ROOT/'manifest.json').read_text(encoding='utf-8'))
def require(ok,msg):
    if not ok: raise ValueError(msg)
def gh(path):
    return json.loads(subprocess.check_output(['gh','api','repos/'+M['repository']+'/'+path]))
def check(p,a):
    return p.is_file() and p.stat().st_size==a['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==a['sha256']
def main():
    (ROOT/'inputs').mkdir(exist_ok=True)
    runs={}
    for a in list(M['targets'].values())+M['native']:
        run=a['run']; aid=a['artifact']; head=a['head']
        if run not in runs:
            r=gh('actions/runs/'+str(run))
            require(r['head_sha']==head and r['status']=='completed' and r['conclusion']=='success','run mismatch')
            jobs=gh('actions/runs/'+str(run)+'/jobs?per_page=100')['jobs']
            require(len(jobs)==(6 if run==46262599470 else 5) and all(j['conclusion']=='success' for j in jobs),'job gate mismatch')
            require(gh('git/commits/'+head)['tree']['sha']==M['trees'][head],'tree mismatch')
            runs[run]=head
        require(runs[run]==head,'run pin mismatch')
        meta=gh('actions/artifacts/'+str(aid))
        require(meta['workflow_run']['id']==run and meta['workflow_run']['head_sha']==head and not meta['expired'] and meta['digest']=='sha256:'+a['sha256'] and meta['size_in_bytes']==a['bytes'],'artifact metadata mismatch')
        p=ROOT/a['file']
        if p.exists():
            require(check(p,a),'existing archive mismatch');continue
        tmp=p.with_suffix('.part')
        try:
            with tmp.open('xb') as f:
                subprocess.run(['gh','api','repos/'+M['repository']+'/actions/artifacts/'+str(aid)+'/zip'],stdout=f,check=True)
            require(check(tmp,a),'archive mismatch')
            tmp.replace(p)
        finally:
            if tmp.exists():tmp.unlink()
        print('PASS',p.name)
    print('Original inputs verified. Run the offline lab verifier next; no device I/O.')
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,subprocess.CalledProcessError) as e:sys.exit('HOLD: '+str(e))
