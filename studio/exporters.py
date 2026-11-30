import html, pathlib, collections, re
from .common import write
from .logic import stamp, tokens, overlap

def conservative_clean(text):
    # Only unambiguous English hesitation tokens; Filipino discourse particles are meaningful.
    return re.sub(r'(?i)(?<!\w)(?:um+|uh+|erm+)(?:\s*[,;])?\s*','',text).strip() or text

def export(dest, verified, diar, speech, optional, metadata, raw, second=None):
    dest=pathlib.Path(dest); rows=verified['turns']; context=optional.get('context',[]); cleaned={}; observations=[]; parse_errors=0
    for b in context:
        parse_errors+=bool(b.get('parse_error')); observations.extend(b.get('observations',[]))
        for x in b.get('cleaned',[]): cleaned[x['id']]=x['text']
    acoustic={x['turn_id']:x for x in optional.get('prosody',[])}; emotional={x['turn_id']:x for x in optional.get('emotion',[])}; events=optional.get('events',[])
    def txt(path,text): (dest/path).write_text(text,encoding='utf-8')
    def line(r,text): return f"[{stamp(r['start'])}–{stamp(r['end'])}] {r['speaker']}: {text}"
    verb=[]; clean=[]; enriched=[]; srt=[]; vtt=['WEBVTT\n']; htmlrows=[]; lookup={}; counts=collections.defaultdict(float)
    for r in rows:
        id=r['id']; lookup[id]=r; t=r['text']; c=cleaned.get(id,conservative_clean(t)); r['cleaned_text']=c; r['cleaning_source']='local_llm_unverified' if id in cleaned else 'conservative_rules'; verb.append(line(r,t)); clean.append(line(r,c)); notes=[]
        notes.extend(r['flags']); notes.extend(acoustic.get(id,{}).get('cues',[])); e=emotional.get(id,{}).get('possible_expression')
        if e: notes.append('Possible expression (experimental model, unverified): '+e)
        related=[x['event'] for x in events if overlap(r['start'],r['end'],x['start'],x['end'])>.25]
        if related: notes.append('Nearby detected sounds (source unknown): '+', '.join(sorted(set(related))))
        enriched.append((r['start'],line(r,t)+(f"\n  [{'; '.join(notes)}]" if notes else '')))
        cue=f"[{r['speaker']}] {t}"; srt.append(f"{len(srt)+1}\n{stamp(r['start'],',')} --> {stamp(r['end'],',')}\n{cue}\n"); vtt.append(f"{stamp(r['start'])} --> {stamp(r['end'])}\n{cue.replace('&','&amp;').replace('<','&lt;')}\n")
        esc=html.escape; htmlrows.append(f'<tr data-speaker="{esc(r["speaker"],quote=True)}"><td><button class="seek" data-time="{r["start"]:.3f}">{stamp(r["start"])}</button></td><td>{esc(r["speaker"])}</td><td><div>{esc(t)}</div><details><summary>Cleaned / annotations</summary>{esc(c)}<br>{esc("; ".join(notes))}</details></td></tr>')
    for g in verified['gaps']: enriched.append((g['start'],f"[{stamp(g['start'])}–{stamp(g['end'])}] [Speech detected but no transcript; review]"))
    for e in events: enriched.append((e['start'],f"[{stamp(e['start'])}–{stamp(e['end'])}] [Possible sound: {e['event']}; source unknown]"))
    txt('transcript.verbatim.txt','\n'.join(verb)+'\n' if verb else ''); txt('transcript.cleaned.txt','\n'.join(clean)+'\n' if clean else ''); txt('transcript.enriched.txt','\n'.join(t for _,t in sorted(enriched))+'\n' if enriched else ''); txt('transcript.srt','\n'.join(srt)); txt('transcript.vtt','\n'.join(vtt))
    txt('speakers.rttm',''.join(f"SPEAKER recording 1 {r['start']:.3f} {r['end']-r['start']:.3f} <NA> <NA> {r['speaker']} <NA> <NA>\n" for r in diar['regular']))
    for r in diar['regular']: counts[r['speaker']]+=r['end']-r['start']
    # Exact sweep for overlapping speech, with no double-count across simultaneous labels.
    edges=[]
    for r in diar['regular']: edges.extend([(r['start'],r['speaker'],1),(r['end'],r['speaker'],-1)])
    active=collections.Counter(); last=0; overlap_time=0
    for t,sp,delta in sorted(edges):
        if len([v for v in active.values() if v>0])>1: overlap_time+=t-last
        active[sp]+=delta; last=t
    report={'speaker_count':diar['speaker_count'],'speaker_seconds':dict(counts),'overlap_seconds':overlap_time,'vad_speech_seconds':sum(r['end']-r['start'] for r in speech),'turns':len(rows),'review_turns':sum(bool(r['flags']) for r in rows),'uncovered_speech':verified['gaps'],'alternatives':verified['alternatives'],'context_parse_errors':parse_errors,'optional_stage_status':metadata['optional_stage_status'],'note':'Model outputs are estimates; absence of flags is not proof of accuracy.'}
    if second: report['secondary_full_backend']=second['backend']; report['secondary_full_segments']=len(second['segments'])
    write(dest/'quality_report.json',report); write(dest/'acoustic_events.json',events); write(dest/'transcript.json',{'metadata':metadata,'turns':rows,'diarization':diar,'speech_regions':speech,'analysis':optional,'review':report,'primary_raw':raw,'secondary_raw':second}); write(dest/'raw_primary.json',raw)
    md=['# Conversation analysis (machine-generated; verify against audio)','',f"Detected speakers: {diar['speaker_count']}",f"Overlap: {overlap_time:.1f} seconds",'', '## Speaking time (may include overlap)']+[f'- {sp}: {sec:.1f} seconds' for sp,sec in sorted(counts.items())]+['','## Contextual observations (unverified)']
    for x in observations:
        refs=', '.join(f"{j} {stamp(lookup[j]['start'])}" for j in x['ids'] if j in lookup); md.append(f"- {x['note']} ({refs})")
    if not observations: md.append('No contextual observations available.')
    md+=['','## Limitations','Emotion and sarcasm are uncertain interpretations, not actual internal states. Gain control and noise affect acoustic cues. Raw dialogue is retained separately.']; txt('conversation_analysis.md','\n'.join(md)+'\n')
    # No external assets. Audio picker means HTML remains portable and does not expose original path.
    html_doc='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Local Transcript Studio</title><style>body{font:16px system-ui;max-width:1050px;margin:2rem auto;padding:0 1rem;color:#222;background:#fafafa}table{border-collapse:collapse;width:100%}td,th{text-align:left;vertical-align:top;padding:12px;border-bottom:1px solid #ddd}button,input,select{font:inherit}header{position:sticky;top:0;background:#fafafa;padding:12px 0}audio{width:100%}tr.active{background:#e6f0ff}details{font-size:.9rem;color:#555}</style><header><h1>Local Transcript Studio</h1><p>Select original audio or working audio.wav to enable synchronized playback. Machine-generated; verify against recording.</p><input type="file" id="file" accept="audio/*,video/*"><audio id="audio" controls></audio><p><input id="search" placeholder="Search transcript"><select id="speaker"><option value="">All speakers</option></select></p></header><table><thead><tr><th>Time</th><th>Speaker</th><th>Transcript</th></tr></thead><tbody>'''+''.join(htmlrows)+'''</tbody></table><script>const a=document.getElementById('audio'),f=document.getElementById('file'),q=document.getElementById('search'),s=document.getElementById('speaker');let url;const rows=[...document.querySelectorAll('tbody tr')];for(const sp of new Set(rows.map(r=>r.dataset.speaker))){const o=document.createElement('option');o.value=sp;o.textContent=sp;s.append(o)}f.onchange=()=>{if(url)URL.revokeObjectURL(url);if(f.files[0]){url=URL.createObjectURL(f.files[0]);a.src=url}};for(const b of document.querySelectorAll('.seek'))b.onclick=()=>{if(a.src){a.currentTime=Number(b.dataset.time);a.play().catch(()=>{})}};function filter(){for(const r of rows)r.hidden=!(r.textContent.toLowerCase().includes(q.value.toLowerCase())&&(!s.value||r.dataset.speaker===s.value))}q.oninput=filter;s.onchange=filter;</script></html>'''; txt('transcript.html',html_doc)
