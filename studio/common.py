import hashlib, json, os, pathlib, tempfile, socket, sys, ipaddress, subprocess, wave
from . import __version__
ROOT = pathlib.Path(__file__).resolve().parents[1]
MODELS = ROOT / 'models'
RATE = 16000
REPOS = {
 'whisper': 'mlx-community/whisper-large-v3-mlx',
 'turbo': 'mlx-community/whisper-large-v3-turbo',
 'moss': 'kuotient/MOSS-Transcribe-Diarize-MLX-8bit',
 'qwen': 'mlx-community/Qwen3-ASR-1.7B-8bit',
 'diar': 'pyannote/speaker-diarization-community-1',
 'llm': 'mlx-community/Qwen3-4B-Instruct-2507-4bit',
 'emotion': 'emotion2vec/emotion2vec_plus_base',
}
def read(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def write(p, value):
    p = pathlib.Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=p.parent, prefix='.tmp-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False); f.flush(); os.fsync(f.fileno())
        os.replace(name, p)
    finally:
        if os.path.exists(name): os.unlink(name)
def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
def fingerprint(p):
    h = hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''): h.update(b)
    return h.hexdigest()
def model_path(name, models=MODELS):
    p = pathlib.Path(models).resolve()/name
    if not p.is_dir() or not (p/'.studio-model.json').is_file():
        raise RuntimeError(f'Missing prepared model {name}: run setup_models.py --models {name}')
    return p

def offline(loopback=False):
    for k,v in {'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','HF_DATASETS_OFFLINE':'1','HF_HUB_DISABLE_TELEMETRY':'1','DO_NOT_TRACK':'1','PYANNOTE_METRICS_ENABLED':'0','GRADIO_ANALYTICS_ENABLED':'False','PIP_NO_INDEX':'1','WANDB_MODE':'disabled','MODELSCOPE_OFFLINE':'1','PYTORCH_ENABLE_MPS_FALLBACK':'1'}.items(): os.environ[k]=v
    def local(host):
        if isinstance(host, bytes): host=host.decode(errors='ignore')
        if host is None: return True
        if host=='localhost': return True
        try: return ipaddress.ip_address(host).is_loopback
        except ValueError: return False
    def audit(event,args):
        if event in ('socket.connect','socket.bind','socket.sendto','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyname_ex','socket.gethostbyaddr'):
            addr=args[1] if event in ('socket.connect','socket.bind','socket.sendto') else args[0]
            if isinstance(addr,tuple): addr=addr[0]
            # AF_UNIX is not needed by model workers; allow in UI for local OS services only.
            unix = event in ('socket.connect','socket.bind','socket.sendto') and getattr(args[0],'family',None)==socket.AF_UNIX
            if not (loopback and (unix or local(addr))): raise PermissionError('Offline mode: network operation blocked')
    sys.addaudithook(audit)

def ffmpeg(*args):
    subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y','-protocol_whitelist','file,pipe',*map(str,args)],check=True)
def duration(p):
    with wave.open(str(p),'rb') as f: return f.getnframes()/f.getframerate()
def clip(p,start,end):
    import numpy as np
    with wave.open(str(p),'rb') as f:
        a=max(0,min(f.getnframes(),round(start*RATE))); b=max(a,min(f.getnframes(),round(end*RATE)))
        f.setpos(a); return np.frombuffer(f.readframes(b-a),dtype='<i2').astype('float32')/32768

def wav_clip(source,target,start,end,denoise=False):
    if denoise:
        ffmpeg('-ss',start,'-i',source,'-t',end-start,'-af','afftdn=nf=-25','-ac','1','-ar',RATE,'-c:a','pcm_s16le',target)
    else:
        with wave.open(str(source),'rb') as f, wave.open(str(target),'wb') as out:
            a=max(0,min(f.getnframes(),round(start*RATE))); b=max(a,min(f.getnframes(),round(end*RATE)))
            f.setpos(a); out.setparams((1,2,RATE,0,'NONE','not compressed')); out.writeframes(f.readframes(b-a))
