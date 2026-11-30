#!/usr/bin/env python3
import argparse, pathlib, sys
from studio.common import ROOT, offline
from studio.pipeline import run, doctor

def parser():
    p=argparse.ArgumentParser(description='Local, resumable, speaker-attributed Taglish transcription')
    p.add_argument('input',nargs='?'); p.add_argument('--batch'); p.add_argument('--doctor',action='store_true'); p.add_argument('--output',default=str(ROOT/'output'))
    p.add_argument('--backend',choices=['whisper','turbo','moss','qwen'],default='whisper'); p.add_argument('--verify-backend',choices=['whisper','turbo','moss','qwen','none'],default='moss'); p.add_argument('--mode',choices=['fast','balanced','accuracy','maximum'],default='accuracy'); p.add_argument('--analysis',choices=['none','acoustic','full'],default='full')
    p.add_argument('--language',choices=['taglish','auto','tl','en'],default='taglish'); p.add_argument('--whisper-tagalog',action='store_true'); p.add_argument('--hotwords',default=''); p.add_argument('--min-speakers',type=int); p.add_argument('--max-speakers',type=int); p.add_argument('--diar-device',choices=['cpu','mps'],default='cpu'); p.add_argument('--chunk-seconds',type=float,default=120); p.add_argument('--padding',type=float,default=5); p.add_argument('--vad-threshold',type=float,default=.35); p.add_argument('--denoise-verify',action='store_true'); p.add_argument('--resume',action='store_true',help='Resume is default'); p.add_argument('--restart',action='store_true'); return p

def main():
    p=parser(); a=p.parse_args(); offline()
    if a.doctor: doctor(); return 0
    if bool(a.input)==bool(a.batch): p.error('Supply one input file or --batch DIRECTORY')
    if not 10<=a.chunk_seconds<=300 or not 0<=a.padding<=15 or not 0<a.vad_threshold<1: p.error('Invalid chunk, padding or VAD threshold')
    if any(x is not None and x<1 for x in (a.min_speakers,a.max_speakers)) or (a.min_speakers and a.max_speakers and a.min_speakers>a.max_speakers): p.error('Invalid speaker range; omit bounds for auto/zero speakers')
    if a.verify_backend=='none': a.verify_backend=None
    if a.mode=='maximum' and (not a.verify_backend or a.backend==a.verify_backend): p.error('Maximum requires two different backends')
    if a.batch:
        files=sorted(x for x in pathlib.Path(a.batch).expanduser().iterdir() if x.is_file() and x.suffix.lower() in ('.m4a','.wav','.mp3','.mp4','.mov','.mkv','.flac','.ogg','.aac','.webm','.m4v'))
        if not files: p.error('No supported files in batch directory')
    else: files=[a.input]
    failed=0
    for f in files:
        try: run(f,a)
        except KeyboardInterrupt: print('Interrupted. Run again to resume.',file=sys.stderr); return 130
        except Exception as e: print(f'ERROR: {f}: {e}',file=sys.stderr); failed+=1
    return 1 if failed else 0
if __name__=='__main__': sys.exit(main())
