"""Pure timestamp, speaker, and transcript operations; no ML dependencies."""
import math, re, difflib, collections

def overlap(a,b,c,d): return max(0,min(b,d)-max(a,c))
def intersects(a,b,regions): return any(overlap(a,b,x['start'],x['end'])>0 for x in regions)
def chunks(total, speech, target=120, padding=5):
    """Nonoverlapping ownership cores plus overlapping inference context; skip no-speech cores."""
    if target<=0 or padding<0: raise ValueError('Invalid chunk configuration')
    pos=0; result=[]
    while pos<total:
        ideal=min(total,pos+target); end=ideal
        if ideal<total:
            gaps=[(x['end']+y['start'])/2 for x,y in zip(speech,speech[1:]) if y['start']-x['end']>=.35 and abs((x['end']+y['start'])/2-ideal)<=min(15,target*.2)]
            if gaps: end=min(gaps,key=lambda z:abs(z-ideal))
        if intersects(pos,end,speech): result.append({'start':max(0,pos-padding),'end':min(total,end+padding),'core_start':pos,'core_end':end})
        pos=end
    return result

def normalize_segments(raw, win, name):
    """Keep all model segments in context; ownership is resolved later."""
    out=[]; offset=win['start']; limit=win['end']-offset
    for s in raw:
        try: a=float(s['start']); b=float(s['end'])
        except (KeyError,TypeError,ValueError): continue
        if not math.isfinite(a) or not math.isfinite(b): continue
        a=max(0,min(limit,a)); b=max(0,min(limit,b)); text=str(s.get('text','')).strip()
        if b<=a or not text: continue
        row={'start':a+offset,'end':b+offset,'text':text,'backend':name,'timing':s.get('timing','segment')}
        for key in ('speaker_id','avg_logprob','no_speech_prob','compression_ratio','flags'):
            if key in s: row[key]=s[key]
        if s.get('words'):
            ws=[]
            for w in s['words']:
                try: c=max(a,float(w['start'])); d=min(b,float(w['end']))
                except (KeyError,TypeError,ValueError): continue
                if d>c and str(w.get('word','')).strip():
                    item={'start':c+offset,'end':d+offset,'word':str(w['word'])}
                    if 'probability' in w and math.isfinite(float(w['probability'])): item['probability']=float(w['probability'])
                    ws.append(item)
            if ws: row['words']=ws
        out.append(row)
    return out

def own(rows, win):
    out=[]; lo=win['core_start']; hi=win['core_end']
    for r in rows:
        if r.get('words'):
            ws=[w for w in r['words'] if lo <= (w['start']+w['end'])/2 < hi]
            if ws:
                z=dict(r,words=ws,start=ws[0]['start'],end=ws[-1]['end'])
                # Preserve original exact segment if no boundary trimming is needed.
                if len(ws)!=len(r['words']): z['text']=''.join(w['word'] for w in ws).strip()
                out.append(z)
        elif lo <= (r['start']+r['end'])/2 < hi:
            z=dict(r)
            if r['start']<lo or r['end']>hi: z['flags']=[*r.get('flags',[]),'chunk_boundary_review']
            out.append(z)
    return out

def speaker(a,b,turns):
    scores=collections.defaultdict(float)
    for t in turns:
        amount=overlap(a,b,t['start'],t['end'])
        if amount: scores[t['speaker']]+=amount
    ranked=sorted(scores.items(),key=lambda x:(-x[1],x[0]))
    if not ranked: return 'UNKNOWN',True
    best,amount=ranked[0]
    return best, amount<.5*(b-a) or (len(ranked)>1 and ranked[1][1]>=.5*amount)

def annotate(rows, exclusive, regular):
    out=[]
    for r in sorted(rows,key=lambda x:(x['start'],x['end'])):
        groups=[]
        for w in r.get('words',[]):
            sp,unc=speaker(w['start'],w['end'],exclusive)
            if not groups or groups[-1][0]!=sp: groups.append((sp,[],[]))
            groups[-1][1].append(dict(w,speaker=sp)); groups[-1][2].append(unc)
        if groups:
            pieces=[dict(r,speaker=sp,words=ws,start=ws[0]['start'],end=ws[-1]['end'],text=r['text'] if len(groups)==1 else ''.join(w['word'] for w in ws).strip(),speaker_uncertain=any(u)) for sp,ws,u in groups]
        else:
            sp,unc=speaker(r['start'],r['end'],exclusive); pieces=[dict(r,speaker=sp,speaker_uncertain=unc)]
        for z in pieces:
            # Require simultaneous time, not just two consecutive speakers in a segment.
            active=[t for t in regular if overlap(z['start'],z['end'],t['start'],t['end'])>0]
            z['overlap_speakers']=sorted({v['speaker'] for i,t in enumerate(active) for u in active[i+1:] if t['speaker']!=u['speaker'] and min(z['end'],t['end'],u['end'])>max(z['start'],t['start'],u['start']) for v in (t,u)})
            flags=list(z.get('flags',[]))
            if z['speaker_uncertain']: flags.append('speaker_uncertain')
            if z['overlap_speakers']: flags.append('overlap')
            if z.get('avg_logprob',0)<-0.8 or z.get('compression_ratio',0)>2.4: flags.append('recognition_uncertain')
            if any(w.get('probability',1)<.45 for w in z.get('words',[])): flags.append('low_word_probability')
            if z.get('timing')=='chunk': flags.append('coarse_timing')
            z['flags']=sorted(set(flags)); z['id']=f'T{len(out)+1:06d}'; out.append(z)
    return out

def uncovered(speech,rows,minimum=1.5):
    gaps=[]; covered=sorted((r['start'],r['end']) for r in rows)
    for s in speech:
        a,b=s['start'],s['end']; cursor=a
        for c,d in covered:
            if d<=cursor: continue
            if c>=b: break
            if c-cursor>=minimum: gaps.append({'start':cursor,'end':min(c,b),'reason':'speech_without_text'})
            cursor=max(cursor,min(d,b))
        if b-cursor>=minimum: gaps.append({'start':cursor,'end':b,'reason':'speech_without_text'})
    return gaps

def tokens(s): return re.findall(r"\w+(?:['’]\w+)*",s.casefold(),re.UNICODE)
def similarity(a,b): return difflib.SequenceMatcher(None,tokens(a),tokens(b),autojunk=False).ratio()
def stamp(t,sep='.'):
    ms=max(0,round(t*1000)); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
    return f'{h:02}:{m:02}:{s:02}{sep}{ms:03}'
