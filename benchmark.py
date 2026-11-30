#!/usr/bin/env python3
"""Offline benchmark against manually checked JSON turns or original WhisperX JSON.
Reference format: [{"start":0.0,"end":2.0,"speaker":"A","text":"Hello po"}].
Speaker turns may overlap. No collar; overlaps included in DER. Normalization documented.
"""
import argparse, json, pathlib, subprocess, sys, time, collections, itertools
from studio.common import offline, read, write, ROOT
from studio.logic import tokens

def edits(a,b):
    last=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1): row.append(min(row[-1]+1,last[j]+1,last[j-1]+(x!=y)))
        last=row
    return last[-1]
def word_seq(rows): return tokens(' '.join(x['text'] for x in sorted(rows,key=lambda x:(x['start'],x['end']))))
def by_speaker(rows):
    d=collections.defaultdict(list)
    for r in rows: d[r.get('speaker','UNKNOWN')].append(r)
    return {k:word_seq(v) for k,v in d.items()}
def cpwer(ref,hyp):
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    a=by_speaker(ref); b=by_speaker(hyp); n=max(len(a),len(b)); a=list(a.values())+[[]]*(n-len(a)); b=list(b.values())+[[]]*(n-len(b)); total=sum(map(len,a))
    if not n: return None,0
    cost=np.array([[edits(x,y) for y in b] for x in a]); i,j=linear_sum_assignment(cost); err=int(cost[i,j].sum()); return (err/total if total else None),err

def der(ref,hyp):
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    a=sorted({r['speaker'] for r in ref}); b=sorted({r['speaker'] for r in hyp}); ai={s:i for i,s in enumerate(a)}; bi={s:i for i,s in enumerate(b)}
    events=collections.defaultdict(list)
    for group,rows in enumerate((ref,hyp)):
        for r in rows:
            if r['end']>r['start']:
                events[r['start']].append((group,r['speaker'],1)); events[r['end']].append((group,r['speaker'],-1))
    act=[collections.Counter(),collections.Counter()]; slices=[]; prev=0.; matrix=np.zeros((len(a),len(b)))
    for t in sorted(events):
        aa={s for s,v in act[0].items() if v>0}; bb={s for s,v in act[1].items() if v>0}; dt=t-prev
        if dt>0:
            slices.append((dt,aa,bb))
            for x,y in itertools.product(aa,bb): matrix[ai[x],bi[y]]+=dt
        for g,s,d in events[t]: act[g][s]+=d
        prev=t
    mapping={}
    if a and b:
        i,j=linear_sum_assignment(-matrix); mapping={b[y]:a[x] for x,y in zip(i,j)}
    total=miss=fa=conf=0.
    for dt,aa,bb in slices:
        total+=dt*len(aa); miss+=dt*max(0,len(aa)-len(bb)); fa+=dt*max(0,len(bb)-len(aa)); correct=sum(mapping.get(s) in aa for s in bb); conf+=dt*(min(len(aa),len(bb))-correct)
    return {'der':(miss+fa+conf)/total if total else None,'reference_speaker_seconds':total,'miss_seconds':miss,'false_alarm_seconds':fa,'confusion_seconds':conf}

def rows(obj):
    if isinstance(obj,list): return obj
    return obj.get('turns',obj.get('segments',[]))
def score(ref,hyp,ref_diar=None,hyp_diar=None):
    a,b=word_seq(ref),word_seq(hyp); err=edits(a,b); cp,cpe=cpwer(ref,hyp)
    ref_diar=ref if ref_diar is None else ref_diar; hyp_diar=hyp if hyp_diar is None else hyp_diar
    # Unknown labels remain explicit clusters; the metric does not identify actual people.
    result={'wer':err/len(a) if a else None,'word_errors':err,'reference_words':len(a),'hypothesis_words':len(b),'cpwer':cp,'cpwer_errors':cpe,'reference_speaker_count':len({x['speaker'] for x in ref_diar}),'hypothesis_speaker_count':len({x['speaker'] for x in hyp_diar})}; result.update(der(ref_diar,hyp_diar)); return result

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('audio',nargs='?'); p.add_argument('--reference',required=True); p.add_argument('--hypothesis',help='Score existing JSON only (e.g. original audio.json)'); p.add_argument('--backends',nargs='+',choices=['whisper','turbo','moss','qwen'],default=['moss','whisper','turbo','qwen']); p.add_argument('--output',default=str(ROOT/'benchmarks'/'results.json')); a=p.parse_args(); offline(); ref_obj=read(a.reference); ref=rows(ref_obj); result=[]
    def compare(name,obj,elapsed=None):
        hyp=rows(obj); rd=ref_obj.get('diarization',{}).get('regular') if isinstance(ref_obj,dict) else None; hd=obj.get('diarization',{}).get('regular') if isinstance(obj,dict) else None
        # Existing WhisperX JSON can have missing speaker labels.
        norm=lambda rr:[dict(r,speaker=r.get('speaker','UNKNOWN')) for r in rr]
        return {'backend':name,'elapsed_seconds_wall':elapsed,**score(norm(ref),norm(hyp),norm(rd) if rd is not None else None,norm(hd) if hd is not None else None)}
    if a.hypothesis: result.append(compare('existing',read(a.hypothesis)))
    else:
        if not a.audio: p.error('Supply audio or --hypothesis')
        for name in a.backends:
            start=time.monotonic(); run=subprocess.run([sys.executable,str(ROOT/'transcribe.py'),a.audio,'--backend',name,'--mode','fast','--analysis','none','--output',str(ROOT/'benchmarks'/'jobs'/name)],text=True,capture_output=True)
            print(run.stdout,end=''); print(run.stderr,end='',file=sys.stderr)
            paths=[s.split('=',1)[1] for s in run.stdout.splitlines() if s.startswith('JOB_DIR=')]
            if run.returncode or not paths: result.append({'backend':name,'error':'Processing failed; see job processing.log','returncode':run.returncode}); continue
            result.append(compare(name,read(pathlib.Path(paths[-1])/'transcript.json'),time.monotonic()-start))
    write(a.output,{'metrics':'Casefolded words, punctuation ignored, apostrophes retained; cpWER uses optimal speaker permutation; DER has no collar, overlap included. WER on overlapping speech depends on ordering. Elapsed time includes checkpoint reuse; for fresh timing clear benchmark job directories or use fresh copies.','results':result}); print(json.dumps(result,indent=2)); return 0
if __name__=='__main__': sys.exit(main())
