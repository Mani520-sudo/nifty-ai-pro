#!/usr/bin/env python3
"""Fixed-profile Mint test bridge. Public queue; no remote shell or broker I/O."""
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

REPO = 'Mani520-sudo/nifty-ai-pro'
ISSUE = 4
OWNER_ID = 121507408
BRANCH = 'acquisition/v12-forward-budget'
BASE = Path.home()/'.local/state/nifty-mint-bridge'
PY = Path.home()/'nifty-combined-validation.dlL4Si/venv/bin/python'
OLD = Path.home()/'nifty-full-validation.irMxCQ'
API = f'https://api.github.com/repos/{REPO}/issues/{ISSUE}/comments'
TESTS = ['test_forward_budget','test_forward_replay','test_forward_runner',
         'test_forward_production','test_forward_witness','test_forward_review_fixes']


def api(url, body=None):
    if not url.startswith(API):
        raise RuntimeError('unexpected API route')
    token = (BASE/'token').read_text().strip()
    request = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
        headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json',
                 'Content-Type':'application/json','User-Agent':'nifty-mint-bridge/1'})
    # Never send a token to redirected destinations.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            return None
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(request,timeout=25) as response:
        raw = response.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:
            raise RuntimeError('oversized API reply')
        return json.loads(raw)


def save(path, value):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w') as f:
        json.dump(value,f)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)


def task(comment):
    try:
        if comment['user']['id']!=OWNER_ID or comment['created_at']!=comment['updated_at']:
            return None
        d=json.loads(comment['body'])
        if (set(d)=={'mint_task','commit','profile'} and type(d['mint_task']) is int
            and d['mint_task']==1 and re.fullmatch('[0-9a-f]{40}',d['commit'])
            and d['profile'] in ('smoke','validate')):
            return d
    except (ValueError,TypeError,KeyError,AttributeError):
        pass
    return None


def git(repo,*args,stdout=None):
    env={'PATH':'/usr/bin:/bin','HOME':str(BASE/'empty'),'GIT_CONFIG_NOSYSTEM':'1',
         'GIT_CONFIG_GLOBAL':'/dev/null','GIT_TERMINAL_PROMPT':'0','LC_ALL':'C'}
    return subprocess.run(['/usr/bin/git','-c','core.hooksPath=/dev/null','-c',
        'protocol.file.allow=never','-C',str(repo),*args],
        env=env,stdout=stdout or subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=180)


def export(commit,work):
    repo=BASE/'git'
    repo.mkdir(exist_ok=True)
    if not (repo/'.git').exists():
        git(repo,'init','--quiet')
    git(repo,'fetch','--quiet','--no-tags',f'https://github.com/{REPO}.git',
        f'+refs/heads/{BRANCH}:refs/heads/approved')
    git(repo,'merge-base','--is-ancestor',commit,'refs/heads/approved')
    with tempfile.TemporaryFile() as archive:
        git(repo,'archive',commit,stdout=archive)
        if archive.tell()>64*1024*1024:
            raise RuntimeError('oversize source')
        archive.seek(0)
        with tarfile.open(fileobj=archive) as tf:
            members=tf.getmembers()
            if len(members)>5000 or sum(m.size for m in members)>64*1024*1024:
                raise RuntimeError('oversize tree')
            for m in members:
                p=Path(m.name)
                if p.is_absolute() or '..' in p.parts or not (m.isfile() or m.isdir()):
                    raise RuntimeError('unsafe source member')
            tf.extractall(work,members=members,filter='data')


def fixtures(work):
    def copy(source,target):
        if source.is_symlink(): raise RuntimeError('symlink fixture')
        if source.is_dir():
            for item in source.iterdir():
                copy(item,target/item.name)
        elif source.is_file():
            if not target.exists():
                if source.stat().st_size>8*1024*1024:
                    raise RuntimeError('oversize fixture')
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source,target)
        else:
            raise RuntimeError('missing fixture')
    for name in ('architecture/v1.1','architecture/phase2b_reference','requirements-warehouse.lock'):
        copy(OLD/name,work/name)
    for name in ('PHASE_2C_WAREHOUSE_REPORT.md','PHASE_2C_WAREHOUSE_OPUS_REVIEW.md',
                 'PHASE_2C_WAREHOUSE_FIX_REPORT.md','PHASE_2C_FINAL_REVIEW.md'):
        copy(OLD/name,work/name)
    # Only historical test source, no caches or data.
    for source in (OLD/'tests').glob('test_*.py'):
        copy(source,work/'tests'/source.name)


def sandbox(work,args):
    cmd=['/usr/bin/bwrap','--unshare-all','--die-with-parent','--new-session',
         '--cap-drop','ALL','--clearenv','--ro-bind','/usr','/usr','--proc','/proc',
         '--dev','/dev','--tmpfs','/tmp','--dir','/etc',
         '--ro-bind',str(PY.parent.parent),str(PY.parent.parent),
         '--ro-bind',str(work),'/work','--chdir','/work',
         '--setenv','HOME','/tmp','--setenv','PATH','/usr/bin:/bin',
         '--setenv','PYTHONPATH','/work:/work/tests','--setenv','PYTHONDONTWRITEBYTECODE','1',
         '--setenv','LC_ALL','C.UTF-8','--setenv','TZ','UTC']
    for name in ('/bin','/lib','/lib64','/sbin'):
        p=Path(name)
        if p.is_symlink(): cmd+=['--symlink',os.readlink(p),name]
        elif p.exists(): cmd+=['--ro-bind',name,name]
    for name in ('/etc/ld.so.cache','/etc/passwd','/etc/group'):
        if Path(name).is_file(): cmd+=['--ro-bind',name,name]
    cmd += ['--',str(PY),'-B',*args]
    # Raw subprocess output remains local and is never uploaded.
    with tempfile.TemporaryFile() as log:
        completed=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,
                                 timeout=600,check=False,env={'PATH':'/usr/bin:/bin'})
        log.seek(0,2)
        size=log.tell()
        log.seek(max(0,size-65536))
        tail=log.read(65536).decode('utf-8','replace')
    (BASE/'last-sandbox.log').write_text(tail)
    matches=re.findall(r'^Ran (\d+) tests? in [0-9.]+s$',tail,re.M)
    count=int(matches[-1]) if matches else 0
    passed=completed.returncode==0
    return passed,count


def run(d):
    with tempfile.TemporaryDirectory(dir=BASE,prefix='run-') as directory:
        work=Path(directory)
        # Test actual namespace and Python before any downloaded project code.
        marker=BASE/'host-only-marker'
        marker.touch(mode=0o600,exist_ok=True)
        host_net=os.stat('/proc/self/ns/net').st_ino
        smoke=("import duckdb, pathlib, os; "
               "assert os.stat('/proc/self/ns/net').st_ino != "+str(host_net)+"; "
               "assert not pathlib.Path("+repr(str(marker))+").exists(); "
               "assert not pathlib.Path("+repr(str(BASE/'token'))+").exists(); "
               "print('ok')")
        ok,_=sandbox(work,['-c',smoke])
        if not ok:
            return {'status':'sandbox_unavailable'}
        if d['profile']=='smoke':
            return {'status':'ok','profile':'smoke'}
        export(d['commit'],work)
        fixtures(work)
        ok,n=sandbox(work,['-m','unittest',*TESTS])
        if not ok or n<44: return {'status':'targeted_failed','targeted_count':n}
        ok,m=sandbox(work,['-m','unittest','discover','-s','tests','-p','test_*.py'])
        return {'status':'ok' if ok and m>=202 else 'regression_failed',
                'targeted_count':n,'regression_count':m}


def main():
    if os.geteuid()==0: raise RuntimeError('never root')
    os.umask(0o077)
    BASE.mkdir(mode=0o700,exist_ok=True)
    (BASE/'empty').mkdir(exist_ok=True)
    history=BASE/'history.json'
    state=json.loads(history.read_text()) if history.exists() else {}
    # Interrupted tasks are not automatically re-executed.
    for ident, entry in state.items():
        if entry['state']=='running':
            entry.update(state='report',result={'status':'interrupted'})
            save(history,state)
        if entry['state']=='report':
            report={'mint_result':1,'task':int(ident),'commit':entry['commit'],**entry['result']}
            api(API,{'body':json.dumps(report,sort_keys=True)})
            entry['state']='done'
            save(history,state)
    for page in range(1,11):
        comments=api(API+f'?per_page=100&page={page}')
        if not isinstance(comments,list): raise RuntimeError('invalid queue')
        for comment in comments:
            d=task(comment)
            ident=str(comment.get('id'))
            if not d or not ident.isdigit() or ident in state: continue
            state[ident]={'state':'running','commit':d['commit']}
            save(history,state)
            try: result=run(d)
            except Exception:
                result={'status':'local_error'}
            state[ident].update(state='report',result=result)
            save(history,state)
            report={'mint_result':1,'task':int(ident),'commit':d['commit'],**result}
            api(API,{'body':json.dumps(report,sort_keys=True)})
            state[ident]['state']='done'
            save(history,state)
            return
        if len(comments)<100: return
    raise RuntimeError('queue exceeds supported size')


if __name__=='__main__':
    try: main()
    except Exception:
        print('Mint bridge: local setup or GitHub communication failed; see local configuration')
        raise SystemExit(1)
