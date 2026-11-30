"""Single local job, independent of browser requests. Durable state and bounded status."""
import pathlib, subprocess, sys, threading, time, signal, re, shutil, os
from .common import ROOT, read, write

DEFAULTS = dict(mode='accuracy', backend='whisper', verify_backend='moss', analysis='full', language='taglish', diar_device='cpu', chunk_seconds=120, denoise_verify=False, hints=False)
CHOICES = dict(mode=('fast','balanced','accuracy','maximum'), backend=('whisper','turbo','moss','qwen'), verify_backend=('whisper','turbo','moss','qwen','none'), analysis=('none','acoustic','full'), language=('taglish','auto','tl','en'), diar_device=('cpu','mps'))

def settings(value):
    s={**DEFAULTS, **{k:v for k,v in value.items() if k in DEFAULTS}}
    for k, values in CHOICES.items():
        if s[k] not in values: raise ValueError('Invalid '+k)
    if type(s['chunk_seconds']) not in (float,int) or not 10<=s['chunk_seconds']<=300: raise ValueError('Invalid chunk duration')
    if any(type(s[k]) is not bool for k in ('hints','denoise_verify')): raise ValueError('Invalid option')
    if s['mode']=='maximum' and s['verify_backend'] in ('none',s['backend']): raise ValueError('Maximum requires two different models')
    return s

class Supervisor:
    def __init__(self, root=ROOT, command=None):
        self.root=pathlib.Path(root); self.output=self.root/'output'; self.output.mkdir(exist_ok=True)
        self.store=self.root/'.studio-state'; self.store.mkdir(exist_ok=True)
        self.file=self.store/'job.json'; self.lock=threading.RLock(); self.proc=None; self.thread=None; self.command=command
        self.state=read(self.file) if self.file.exists() else {'state':'idle'}
        if self.state['state'] in ('running','pausing','starting'):
            self.state['state']='interrupted'; self.persist()
    def persist(self): write(self.file,self.state)
    def snapshot(self):
        with self.lock: return dict(self.state, alive=self.proc is not None and self.proc.poll() is None)
    def start(self, source, options):
        with self.lock:
            if (self.thread and self.thread.is_alive()) or self.proc is not None or self.state['state'] in ('starting','running','pausing'): raise ValueError('A recording is already processing.')
            p=pathlib.Path(source).expanduser().resolve(strict=True)
            if not p.is_file(): raise ValueError('Choose a recording file.')
            s=settings(options)
            if not self.command and not shutil.which('ffmpeg'): raise ValueError('FFmpeg is not installed.')
            if shutil.disk_usage(self.output).free < 256*1024**2: raise ValueError('Not enough available storage.')
            self.state=dict(state='starting',source=str(p),name=p.name,settings=s,stage='Preparing recording',completed=None,total=None,job=None,started=time.time(),last_activity=time.time(),attempt=0)
            self.persist()
            self.thread=threading.Thread(target=self._run,daemon=True); self.thread.start()
            return self.snapshot()
    def _cmd(self):
        s=self.state['settings']; cmd=[sys.executable,str(self.root/'transcribe.py'),self.state['source'],'--output',str(self.output)]
        for k in CHOICES: cmd.extend(['--'+k.replace('_','-'),s[k]])
        cmd.extend(['--chunk-seconds',str(s['chunk_seconds'])])
        if s['hints']: cmd.extend(['--min-speakers','4','--max-speakers','6'])
        if s['denoise_verify']: cmd.append('--denoise-verify')
        return self.command if self.command else cmd
    def _line(self,line):
        with self.lock:
            self.state['last_activity']=time.time()
            if line.startswith('JOB_DIR='): self.state['job']=pathlib.Path(line[8:].strip()).name
            elif line.startswith('Starting '): self.state.update(stage=line[9:].strip(),completed=None,total=None)
            elif line.startswith('Preparing audio'): self.state.update(stage='Preparing audio',completed=None,total=None)
            elif line.startswith('Core transcript ready'): self.state['core_ready']=True
            elif line.startswith('Resumed '): self.state.update(stage=line[8:].strip(),completed=None,total=None)
            else:
                m=re.fullmatch(r'Progress (\d+)/(\d+)',line.strip())
                if m: self.state.update(completed=int(m[1]),total=int(m[2]))
                if line.startswith('ERROR:'): self.state['error']=line.strip()[-1500:]
    def _run(self):
        try:
            for attempt in range(2):
                with self.lock:
                    if self.state['state']=='pausing': break
                    self.state.update(state='running',attempt=attempt,completed=None,total=None)
                    if attempt: self.state['stage']='Recovering processing'
                    self.proc=subprocess.Popen(self._cmd(),cwd=self.root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',bufsize=1,start_new_session=True)
                    self.persist()
                with (self.store/'supervisor.log').open('a',encoding='utf-8') as log, self.proc.stdout as lines:
                    last=0
                    for line in lines:
                        log.write(line); log.flush(); self._line(line.rstrip())
                        if time.monotonic()-last>=1:
                            with self.lock: self.persist()
                            last=time.monotonic()
                code=self.proc.wait()
                with self.lock:
                    self.proc=None; paused=self.state['state']=='pausing'
                    # Only retry an explicitly identified worker termination, with identical parameters.
                    retry=not paused and attempt==0 and code!=0 and bool(re.search(r'failed \(exit -(?:9|11|6)\)',self.state.get('error','')))
                    if retry: self.state.pop('error',None); continue
                    self.state['state']='paused' if paused else ('completed' if code==0 else 'failed'); self.state['exit_code']=code; break
            with self.lock:
                if self.state['state']=='pausing': self.state['state']='paused'
        except Exception as e:
            with self.lock: self.state.update(state='failed',error=str(e))
        finally:
            with self.lock: self.proc=None; self.persist()
    def pause(self):
        with self.lock:
            if self.state['state'] not in ('running','starting'): raise ValueError('No running recording.')
            self.state['state']='pausing'; self.persist()
            if self.proc and self.proc.poll() is None:
                try: self.proc.send_signal(signal.SIGINT)
                except ProcessLookupError: pass
            return self.snapshot()
    def resume(self):
        with self.lock:
            if self.state['state'] not in ('paused','failed','interrupted'): raise ValueError('No interrupted recording.')
            return self.start(self.state['source'],self.state['settings'])
