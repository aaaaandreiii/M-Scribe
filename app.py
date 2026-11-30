#!/usr/bin/env python3
"""Offline local browser application; standard library server, no Gradio."""
import http.server, pathlib, json, urllib.parse as url, secrets, shutil, threading, mimetypes, os, re, fcntl
from studio.common import ROOT, offline, read, write
from studio.supervisor import Supervisor, DEFAULTS, settings
from studio.logic import stamp

HOST='127.0.0.1:7860'
TOKEN=secrets.token_urlsafe(32)
WEB=ROOT/'web'
SUP=None
EDIT_LOCK=threading.RLock()
FILES={'transcript.verbatim.txt','transcript.cleaned.txt','transcript.enriched.txt','transcript.json','transcript.srt','transcript.vtt','speakers.rttm','conversation_analysis.md','transcript.html','quality_report.json','acoustic_events.json','raw_primary.json'}

def job(name):
    if not name or pathlib.Path(name).name!=name or name in ('.','..'): raise ValueError('Invalid recording')
    p=SUP.output/name
    if not p.is_dir() or p.is_symlink() or p.resolve().parent!=SUP.output.resolve(): raise ValueError('Recording not found')
    return p

def corrections(p):
    f=p/'manual_corrections.json'; return {r['id']:r for r in read(f)} if f.exists() else {}

def rows(p):
    data=read(p/'transcript.json'); edits=corrections(p)
    return [{**r,**{k:v for k,v in edits.get(r['id'],{}).items() if k in ('speaker','text')}} for r in data['turns']]

def save(p, item):
    with EDIT_LOCK:
        data=read(p/'transcript.json'); original={r['id']:r for r in data['turns']}; edits=corrections(p)
        rid=item.get('id'); speaker=item.get('speaker'); text=item.get('text')
        if rid not in original or not isinstance(speaker,str) or not isinstance(text,str) or len(speaker)>300 or len(text)>50000: raise ValueError('Invalid edit')
        old=original[rid]; before=edits.get(rid,old)
        if 'previous' in item and item['previous']!={k:before[k] for k in ('speaker','text')}: raise ValueError('This passage changed in another tab. Reload before editing.')
        if speaker==old['speaker'] and text==old['text']: edits.pop(rid,None)
        else: edits[rid]=dict(id=rid,speaker=speaker,text=text)
        write(p/'manual_corrections.json',list(edits.values()))
        return {'saved':True}

def recent():
    result=[]
    for p in SUP.output.iterdir():
        if not p.is_dir() or p.is_symlink(): continue
        if (p/'transcript.json').is_file() or (p/'checkpoints').is_dir():
            result.append(dict(id=p.name,name=re.sub(r'-[0-9a-f]{12}$','',p.name),ready=(p/'transcript.json').is_file(),mtime=p.stat().st_mtime))
    return sorted(result,key=lambda r:-r['mtime'])[:100]

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def allowed(self):
        return self.headers.get('Host')==HOST and self.headers.get('Origin','http://'+HOST)=='http://'+HOST and self.headers.get('Sec-Fetch-Site','same-origin') in ('same-origin','none')
    def headers_common(self):
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; media-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
    def reply(self,obj,status=200):
        b=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(status); self.headers_common(); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def file(self,p,download=False):
        if not p.is_file() or p.is_symlink(): raise ValueError('File unavailable')
        n=p.stat().st_size; a=0; b=n-1; partial=False
        rng=self.headers.get('Range')
        if rng and p.suffix=='.wav':
            m=re.fullmatch(r'bytes=(\d*)-(\d*)',rng)
            if not m or not (m[1] or m[2]): self.send_error(416); return
            if not m[1]: a=max(0,n-int(m[2]))
            else: a=int(m[1]); b=min(b,int(m[2])) if m[2] else b
            if a>b or a>=n: self.send_error(416); return
            partial=True
        self.send_response(206 if partial else 200); self.headers_common(); self.send_header('Content-Type',mimetypes.guess_type(p.name)[0] or 'application/octet-stream'); self.send_header('Content-Length',str(b-a+1))
        if p.suffix=='.wav': self.send_header('Accept-Ranges','bytes')
        if partial: self.send_header('Content-Range',f'bytes {a}-{b}/{n}')
        if download: self.send_header('Content-Disposition',f'attachment; filename="{p.name}"')
        self.end_headers()
        with p.open('rb') as f:
            f.seek(a); left=b-a+1
            while left:
                block=f.read(min(left,256*1024))
                if not block: break
                self.wfile.write(block); left-=len(block)
    def do_GET(self):
        if not self.allowed(): self.send_error(403); return
        try:
            u=url.urlsplit(self.path); q=url.parse_qs(u.query); get=lambda k,d='':q.get(k,[d])[0]
            if u.path in ('/','/app.js','/style.css'):
                self.file(WEB/('index.html' if u.path=='/' else u.path[1:])); return
            if u.path=='/api/init': self.reply(dict(token=TOKEN,defaults=read(SUP.store/'preferences.json') if (SUP.store/'preferences.json').exists() else DEFAULTS)); return
            if u.path=='/api/status': self.reply(SUP.snapshot()); return
            if u.path=='/api/jobs': self.reply(recent()); return
            if u.path not in ('/api/transcript','/api/insights','/api/audio','/api/export'): self.send_error(404); return
            p=job(get('job'))
            if u.path=='/api/audio': self.file(p/'audio.wav'); return
            if u.path=='/api/export':
                name=get('file')
                if name=='corrected.txt':
                    text='\n'.join(f"[{stamp(r['start'])}–{stamp(r['end'])}] {r['speaker']}: {r['text']}" for r in rows(p))+'\n'; b=text.encode(); self.send_response(200); self.headers_common(); self.send_header('Content-Type','text/plain; charset=utf-8'); self.send_header('Content-Disposition','attachment; filename="transcript.corrected.txt"'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b); return
                if name not in FILES: raise ValueError('Invalid export')
                self.file(p/name,True); return
            if u.path=='/api/insights':
                data=read(p/'transcript.json'); report=data['review']; self.reply({k:report.get(k) for k in ('speaker_count','speaker_seconds','review_turns','optional_stage_status','note','uncovered_speech')}); return
            data=read(p/'transcript.json'); rr=rows(p); query=get('q').casefold(); speaker=get('speaker'); review=get('review')=='1'; speakers=sorted({r['speaker'] for r in rr}); rr=[r for r in rr if (not query or query in (r['speaker']+' '+r['text']).casefold()) and (not speaker or r['speaker']==speaker) and (not review or r.get('flags'))]; offset=max(0,int(get('offset','0'))); self.reply(dict(rows=[{k:r.get(k) for k in ('id','start','end','speaker','text','flags')} for r in rr[offset:80+offset]],total=len(rr),speakers=speakers,name=data['metadata']['source_name'],review_count=data['review']['review_turns'])); return
        except (BrokenPipeError,ConnectionResetError): return
        except (ValueError, OSError, KeyError, TypeError) as e: self.reply({'error':str(e)},400)
    def do_POST(self):
        if not self.allowed() or not secrets.compare_digest(self.headers.get('X-Studio-Token',''),TOKEN): self.send_error(403); return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n<0: raise ValueError('Invalid length')
            if self.path=='/api/upload':
                name=pathlib.Path(url.unquote(self.headers.get('X-Filename',''))).name
                if not name or name in ('.','..') or n<=0 or n>20*1024**3: raise ValueError('Invalid recording file')
                if shutil.disk_usage(SUP.store).free<n+256*1024**2: raise ValueError('Not enough storage')
                folder=SUP.store/'recordings'/secrets.token_hex(12); folder.mkdir(parents=True); p=folder/name
                try:
                    with p.open('xb') as f:
                        left=n
                        while left:
                            b=self.rfile.read(min(left,1024*1024))
                            if not b: raise ValueError('Recording transfer interrupted')
                            f.write(b); left-=len(b)
                except BaseException: shutil.rmtree(folder); raise
                self.reply({'source':str(p),'name':name}); return
            if n>1024*1024: raise ValueError('Request too large')
            item=json.loads(self.rfile.read(n) or b'{}')
            if not isinstance(item,dict): raise ValueError('Invalid request')
            if self.path=='/api/start': self.reply(SUP.start(item['source'],item.get('settings',{})))
            elif self.path=='/api/pause': self.reply(SUP.pause())
            elif self.path=='/api/resume': self.reply(SUP.resume())
            elif self.path=='/api/preferences': s=settings(item); write(SUP.store/'preferences.json',s); self.reply(s)
            elif self.path=='/api/edit': self.reply(save(job(item['job']),item))
            else: self.send_error(404)
        except (BrokenPipeError,ConnectionResetError): return
        except (ValueError,OSError,KeyError,TypeError) as e: self.reply({'error':str(e)},400)

def main():
    global SUP
    offline(loopback=True); store=ROOT/'.studio-state'; store.mkdir(exist_ok=True)
    with (store/'server.lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise SystemExit('Studio is already open at http://'+HOST)
        SUP=Supervisor()
        with http.server.ThreadingHTTPServer(('127.0.0.1',7860),Handler) as server:
            print('Open http://'+HOST+' in your browser. Keep this terminal open.',flush=True)
            try: server.serve_forever()
            except KeyboardInterrupt:
                if SUP.snapshot()['state'] in ('running','starting'): SUP.pause()
                print('Closing Studio; completed checkpoints retained.',flush=True)
                import time
                for _ in range(150):
                    if not SUP.snapshot()['alive'] and SUP.snapshot()['state']!='pausing': break
                    time.sleep(.1)
if __name__=='__main__': main()
