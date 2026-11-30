import pathlib, os, sys, subprocess, time, sqlite3, fcntl, importlib.metadata, shutil, platform, json
from .common import ROOT, MODELS, REPOS, fingerprint, digest, write, read, model_path, ffmpeg, duration
from .exporters import export
from . import __version__

def packages():
    result={}
    for name in ('mlx','mlx-whisper','mlx-audio','mlx-lm','torch','pyannote.audio','silero-vad','onnxruntime','tensorflow','funasr','praat-parselmouth'):
        try: result[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: result[name]=None
    return result

def doctor():
    print('Platform:',platform.platform(),'arch:',platform.machine(),'Python:',sys.version.split()[0]); print('FFmpeg:',shutil.which('ffmpeg')); print('Free GB:',round(shutil.disk_usage(ROOT).free/1e9,1)); print('Packages:',json.dumps(packages(),indent=2)); print('Prepared models:')
    for n in [*REPOS,'yamnet']:
        try: print(n,read(model_path(n)/'.studio-model.json'))
        except RuntimeError: print(n,'not prepared')
    print('This is an inventory, not a model inference or OS network-isolation test.')

def run(source,args):
    source=pathlib.Path(source).expanduser().resolve(strict=True)
    if not source.is_file(): raise ValueError('Source must be a regular local file')
    h=fingerprint(source); dest=pathlib.Path(args.output).expanduser().resolve()/(source.stem+'-'+h[:12]); dest.mkdir(parents=True,exist_ok=True); print('JOB_DIR='+str(dest),flush=True)
    with open(dest/'.job.lock','a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError('This job is already running')
        return _run(source,args,h,dest)

def _run(source,args,h,dest):
    start=time.monotonic(); db=sqlite3.connect(dest/'jobs.sqlite'); db.execute('CREATE TABLE IF NOT EXISTS stages (name TEXT, key TEXT, state TEXT, elapsed REAL, error TEXT, PRIMARY KEY(name,key))'); db.commit(); ck=dest/'checkpoints'; ck.mkdir(exist_ok=True); vers=packages(); log=dest/'processing.log'
    def note(s):
        print(s,flush=True)
        with log.open('a',encoding='utf-8') as f: f.write(s+'\n')
    def model_rev(name):
        try: return read(model_path(name)/'.studio-model.json')
        except RuntimeError: return None
    def stage(name,worker,params,deps=(),models=(),pkgs=(),optional=False):
        sig=digest({'version':'0.1.0','source':h,'params':params,'deps':[fingerprint(p) for p in deps],'models':{n:model_rev(n) for n in models},'packages':{n:vers.get(n) for n in pkgs}})[:20]; path=ck/name/sig/'result.json'; path.parent.mkdir(parents=True,exist_ok=True)
        if args.restart and path.parent.exists(): shutil.rmtree(path.parent); path.parent.mkdir(parents=True)
        if path.exists():
            try:
                cached=read(path)
                if not isinstance(cached,dict if name in ('diar','verify') or name.startswith('asr-') else list): raise ValueError('Invalid checkpoint shape')
            except (ValueError,OSError):
                os.replace(path,path.with_name('result.invalid-'+str(time.time_ns())+'.json'))
                note(f'Invalid checkpoint {name}; recomputing')
            else:
                db.execute('INSERT OR REPLACE INTO stages VALUES(?,?,?,?,?)',(name,sig,'done',0,None)); db.commit(); note(f'Resumed {name}'); return path
        cfg=path.parent/'config.json'; conf={**params,'chunk_dir':str(path.parent/'chunks')}; write(cfg,conf); ts=time.monotonic(); note(f'Starting {name}')
        db.execute('INSERT OR REPLACE INTO stages VALUES(?,?,?,?,?)',(name,sig,'running',0,None)); db.commit()
        try:
            p=subprocess.Popen([sys.executable,'-m','studio.worker',worker,str(cfg),str(path)],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1,start_new_session=True)
            try:
                for line in p.stdout: note(line.rstrip())
                code=p.wait()
            except BaseException:
                import signal
                try: os.killpg(p.pid,signal.SIGTERM)
                except ProcessLookupError: pass
                try: p.wait(timeout=10)
                except subprocess.TimeoutExpired: os.killpg(p.pid,signal.SIGKILL); p.wait()
                raise
            if code or not path.exists(): raise RuntimeError(f'{name} failed (exit {code}); see {log}. If memory-related, retry with smaller chunks or CPU diarization.')
            db.execute('INSERT OR REPLACE INTO stages VALUES(?,?,?,?,?)',(name,sig,'done',time.monotonic()-ts,None)); db.commit(); return path
        except Exception as e:
            db.execute('INSERT OR REPLACE INTO stages VALUES(?,?,?,?,?)',(name,sig,'failed',time.monotonic()-ts,str(e))); db.commit()
            if optional: note('Optional stage unavailable: '+str(e)); return None
            raise
    audio=dest/'audio.wav'
    if not audio.exists() or args.restart:
        note('Preparing audio'); tmp=dest/'audio.tmp.wav'; ffmpeg('-i',source,'-map','0:a:0','-vn','-ac','1','-ar',16000,'-c:a','pcm_s16le',tmp); os.replace(tmp,audio)
    total=duration(audio)
    if total<=0: raise RuntimeError('Audio stream is empty')
    base={'audio':str(audio),'duration':total}; v=stage('vad','vad',{**base,'vad_threshold':args.vad_threshold},pkgs=('silero-vad','onnxruntime','torch')); speech=read(v)
    d=stage('diar','diar',{**base,'vad':str(v),'diar_device':args.diar_device,'min_speakers':args.min_speakers,'max_speakers':args.max_speakers},(v,),('diar',),('pyannote.audio','torch'))
    opts={**base,'vad':str(v),'language':args.language,'whisper_tagalog':args.whisper_tagalog,'hotwords':args.hotwords,'padding':args.padding,'chunk_seconds':args.chunk_seconds}
    primary=stage('asr-'+args.backend,'asr',{**opts,'backend':args.backend},(v,),(args.backend,),('mlx','mlx-whisper','mlx-audio'))
    alternate=args.verify_backend if args.mode!='fast' else None
    if alternate and speech and model_rev(alternate) is None: raise RuntimeError(f'Prepare verification model {alternate} or use --verify-backend none')
    if alternate==args.backend: alternate=None
    secondary=None
    if args.mode=='maximum' and alternate:
        secondary=stage('asr-'+alternate,'asr',{**opts,'backend':alternate},(v,),(alternate,),('mlx','mlx-whisper','mlx-audio'))
    verified=stage('verify','verify',{**opts,'primary':str(primary),'diar':str(d),'verify_backend':alternate,'denoise_verify':args.denoise_verify,'secondary':str(secondary) if secondary else None,'mode':args.mode},(v,d,primary,*([secondary] if secondary else [])),tuple([alternate] if alternate else []),('mlx','mlx-whisper','mlx-audio'))
    optional={}; status={}; level=args.analysis
    # Publish the core transcript before optional models. Never replace an existing
    # transcript early (it may contain a different completed configuration).
    if not (dest/'transcript.json').exists():
        core_meta={'source_name':source.name,'source_sha256':h,'duration':total,'settings':{k:v for k,v in vars(args).items() if k not in ('input','batch')},'optional_stage_status':{'analysis':'pending'},'version':__version__}
        export(dest,read(verified),read(d),speech,{},core_meta,read(primary),read(secondary) if secondary else None)
        note('Core transcript ready')
    for name, enabled, models, pkgs in [('prosody',level in ('acoustic','full'),(),('praat-parselmouth',)),('events',level in ('acoustic','full'),('yamnet',),('tensorflow',)),('emotion',level=='full',('emotion',),('funasr',)),('context',level=='full',('llm',),('mlx-lm','mlx'))]:
        if not enabled: status[name]='disabled'; continue
        if name!='events' and not read(verified)['turns']: status[name]='no_speech'; continue
        if any(model_rev(n) is None for n in models): status[name]='model_not_prepared'; note(f'Skipping {name}: prepare {models}'); continue
        path=stage(name,name,{**base,'verified':str(verified)},(verified,) if name!='events' else (),models,pkgs,optional=True); status[name]='done' if path else 'failed';
        if path: optional[name]=read(path)
    metadata={'source_name':source.name,'source_sha256':h,'duration':total,'settings':{k:v for k,v in vars(args).items() if k not in ('input','batch')},'model_revisions':{n:model_rev(n) for n in [*REPOS,'yamnet']},'packages':vers,'optional_stage_status':status,'elapsed_seconds_current_run':time.monotonic()-start,'audio_policy':'first audio stream, mono mix; original untouched','version':__version__}
    export(dest,read(verified),read(d),speech,optional,metadata,read(primary),read(secondary) if secondary else None); db.close(); note('Finished: '+str(dest)); return dest
