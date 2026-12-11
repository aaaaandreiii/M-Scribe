'use strict';
const $=id=>document.getElementById(id), main=$('main');
let token='',prefs={},status={},screen='',source='',readerView=null,epoch=0,noticeTimer,uploading=false,actionBusy=false;
const active=s=>['starting','running','pausing'].includes(s.state), resumable=s=>['failed','paused','interrupted'].includes(s.state);
const stages={'vad':'Detecting speech','diar':'Identifying speakers','asr-whisper':'Transcribing','asr-turbo':'Transcribing','asr-moss':'Transcribing','asr-qwen':'Transcribing','verify':'Checking transcript','prosody':'Analyzing speech','events':'Detecting sounds','emotion':'Analyzing expression','context':'Analyzing context'};
function node(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
function button(text,fn,cls=''){const b=node('button',text,cls);b.type='button';b.onclick=fn;return b}
function title(text){main.append(node('h1',text))}
function setScreen(next) {
    if (readerView) {
        clearTimeout(readerView.searchTimer);
        readerView.audio.pause();
        readerView = null;
    }
    screen = next;
    epoch++;
    main.classList.toggle('recording-reader', next === 'reader');
    main.setAttribute('aria-live', next === 'reader' ? 'off' : 'polite');
    main.replaceChildren();
    window.scrollTo(0, 0);
}
function notice(t){$('notice').textContent=t;$('notice').hidden=false;clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>$('notice').hidden=true,5500)}
async function api(path,data){const opts=data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Studio-Token':token},body:JSON.stringify(data)};const r=await fetch('/api/'+path,opts);let o;try{o=await r.json()}catch{throw Error('Could not connect to Studio.')}if(!r.ok)throw Error(o.error||'Request failed');return o}
function query(p){return new URLSearchParams(p).toString()}
async function action(b,fn,label='Working…'){if(actionBusy)return;actionBusy=true;const old=b.textContent;b.disabled=true;b.textContent=label;try{await fn()}catch(e){notice(e.message)}finally{actionBusy=false;b.disabled=false;b.textContent=old}}
function loading(t){const x=node('div',undefined,'center');x.append(node('span',undefined,'spinner'),node('p',t));main.append(x)}
async function home(){setScreen('home');const e=epoch;title('Recordings');if(active(status)||resumable(status)){const panel=node('div',undefined,'panel'),r=node('div',undefined,'row');r.append(node('span',status.name||'Current recording'),button(active(status)?'View progress':'Resume',processing,'primary'));panel.append(r);main.append(panel)}const drop=node('section',undefined,'center drop');drop.append(node('h2','New transcript'));const file=node('input');file.type='file';file.accept='audio/*,video/*,.m4a,.wav,.mp3,.mp4,.mov,.mkv,.flac,.ogg,.aac,.webm,.m4v';file.hidden=true;file.onchange=()=>{if(file.files[0])upload(file.files[0])};const choose=button('Choose recording',()=>file.click(),'primary');drop.append(choose,file,node('p','or drop a recording here','muted'));drop.ondragover=e=>{e.preventDefault();drop.classList.add('drag')};drop.ondragleave=()=>drop.classList.remove('drag');drop.ondrop=e=>{e.preventDefault();drop.classList.remove('drag');if(e.dataTransfer.files[0])upload(e.dataTransfer.files[0])};main.append(drop);const d=node('details'),sum=node('summary','Use existing local file path'),inp=node('input');inp.placeholder='/Volumes/…/recording.m4a';inp.className='full';d.append(sum,inp,button('Continue',()=>{if(inp.value.trim())prepare(inp.value.trim(),inp.value.split('/').pop())}));main.append(d);main.append(node('h2','Recents'));const list=node('div',undefined,'panel');list.append(node('small','Loading…'));main.append(list);try{const jobs=await api('jobs');if(e!==epoch)return;list.replaceChildren();if(!jobs.length)list.append(node('small','No recordings yet'));for(const j of jobs){const r=node('div',undefined,'row');const name=node('div');name.append(node('strong',j.name),node('div',j.ready?'Transcript available':'Interrupted · select original file to resume','muted'));r.append(name);if(j.ready)r.append(button('Open',()=>reader(j.id)));list.append(r)}}catch(e){list.textContent=e.message}}
function upload(file){if(uploading)return;uploading=true;setScreen('upload');title('Opening recording');const p=node('progress');p.max=1;p.value=0;const msg=node('p','Copying recording locally…','muted');main.append(p,msg);const xhr=new XMLHttpRequest();xhr.open('POST','/api/upload');xhr.setRequestHeader('X-Studio-Token',token);xhr.setRequestHeader('X-Filename',encodeURIComponent(file.name));xhr.upload.onprogress=e=>{if(e.lengthComputable){p.value=e.loaded/e.total;msg.textContent=`Copying recording locally · ${Math.floor(100*p.value)}%`}};xhr.onload=()=>{uploading=false;try{const o=JSON.parse(xhr.responseText);if(xhr.status!==200)throw Error(o.error);prepare(o.source,o.name)}catch(e){notice(e.message);home()}};xhr.onerror=()=>{uploading=false;notice('Could not open recording');home()};xhr.onabort=()=>{uploading=false;home()};main.append(button('Cancel',()=>xhr.abort()));xhr.send(file)}
const choices={language:[['taglish','Taglish'],['auto','Automatic'],['tl','Filipino'],['en','English']],mode:[['fast','Fast'],['balanced','Balanced'],['accuracy','High accuracy'],['maximum','Maximum accuracy']],backend:['whisper','turbo','moss','qwen'],verify_backend:['moss','whisper','turbo','qwen','none'],analysis:[['full','Full'],['acoustic','Acoustic'],['none','Off']],diar_device:['cpu','mps']};
function field(key,label,values){const row=node('label',label);let input;if(choices[key]){input=node('select');for(const v of choices[key]){const [val,t]=Array.isArray(v)?v:[v,v];const o=node('option',t);o.value=val;input.append(o)}input.value=values[key]}else{input=node('input');input.type=key==='chunk_seconds'?'number':'checkbox';if(input.type==='number'){input.min=10;input.max=300;input.value=values[key]}else input.checked=values[key]}input.onchange=()=>values[key]=input.type==='checkbox'?input.checked:input.type==='number'?Number(input.value):input.value;row.append(input);return row}
function options(container,v,advanced){container.append(field('language','Language',v),field('mode','Quality',v));const d=node('details');d.append(node('summary','More options'));for(const [k,l] of [['analysis','Supplementary analysis'],['hints','Known 4–6 speakers'],['backend','Primary model'],['verify_backend','Verification model'],['diar_device','Speaker detection device'],['chunk_seconds','Chunk seconds'],['denoise_verify','Denoise verification']])d.append(field(k,l,v));if(advanced)d.open=true;container.append(d)}
function prepare(path,name){source=path;setScreen('prepare');title('New transcript');main.append(node('p',name,'muted'));const v={...prefs},panel=node('div',undefined,'panel');options(panel,v,false);main.append(panel);const b=button('Transcribe',()=>action(b,async()=>{status=await api('start',{source,settings:v});processing()},'Starting…'),'primary full');main.append(b)}
function settingsScreen(){setScreen('settings');title('Settings');const v={...prefs},p=node('div',undefined,'panel');options(p,v,true);main.append(p,node('p','Appearance follows your system.','muted'));const b=button('Save preferences',()=>action(b,async()=>{prefs=await api('preferences',v);notice('Preferences saved');home()},'Saving…'),'primary full');main.append(b)}
function processing(){setScreen('processing');title(status.name||'Recording');const box=node('div',undefined,'center panel');box.id='progressBox';main.append(box);const details=node('details');details.append(node('summary','Processing details'));const pre=node('pre');pre.id='details';details.append(pre);main.append(details);renderProgress()}
function renderProgress(){const box=$('progressBox');if(!box)return;const s=status;box.replaceChildren();const run=active(s);const stage=stages[s.stage]||s.stage||'Preparing recording';if(run){if(s.total>0&&s.completed!==null){const p=node('progress');p.max=s.total;p.value=s.completed;box.append(p,node('h1',`${Math.floor(100*s.completed/s.total)}%`),node('small',`${s.completed} of ${s.total} completed in this stage`))}else box.append(node('span',undefined,'spinner'));box.append(node('h2',s.state==='pausing'?'Saving progress…':stage));if(Date.now()/1000-s.last_activity>90)box.append(node('p',s.alive?'Worker is running; no recent progress reported.':'Waiting for worker status…','muted'));const b=button('Pause',()=>action(b,async()=>{status=await api('pause',{});renderProgress()},'Pausing…'));b.disabled=s.state==='pausing';box.append(b);if(s.core_ready&&s.job)box.append(button('Open transcript',()=>reader(s.job),'primary'))}else if(s.state==='completed'){box.append(node('h1','Transcript ready'),button('Open transcript',()=>reader(s.job),'primary'))}else if(resumable(s)){box.append(node('h1',s.state==='paused'?'Processing paused':'Processing interrupted'),node('p','Completed checkpoints can be reused.','muted'));const b=button('Resume',()=>action(b,async()=>{status=await api('resume',{});renderProgress()},'Resuming…'),'primary');box.append(b);if(s.core_ready&&s.job)box.append(button('Open transcript',()=>reader(s.job)))}else box.append(node('p','No active recording'));$('details').textContent=[`Stage: ${stage}`,s.attempt?'Automatic retry: '+s.attempt:null,s.error||null,'Technical logs: .studio-state/supervisor.log'].filter(Boolean).join('\n')}
const isReader = view => screen === 'reader' && readerView === view;

async function reader(id) {
    setScreen('reader');
    title('Transcript');

    const view = readerView = {
        id, tab: 'transcript', review: 'flagged', insight: 'events', offset: 0, request: 0,
        audio: node('audio'), body: node('section', undefined, 'reader-results'),
        duration: node('p', undefined, 'recording-duration'), analysis: node('div', undefined, 'analysis-update'),
    };
    view.body.tabIndex = -1;
    view.audio.controls = true;
    view.audio.preload = 'metadata';
    view.audio.src = '/api/audio?' + query({job: id});
    view.audio.setAttribute('aria-label', 'Recording playback');
    view.audio.addEventListener('loadedmetadata', () => {
        try {
            const saved = Number(localStorage.getItem('position:' + id));
            if (!view.hasSeeked && saved > 0 && saved < view.audio.duration) view.audio.currentTime = saved;
        } catch {}
    });
    let savedSecond;
    view.audio.addEventListener('timeupdate', () => {
        const second = Math.floor(view.audio.currentTime);
        if (second !== savedSecond && second % 5 === 0) {
            savedSecond = second;
            try { localStorage.setItem('position:' + id, String(view.audio.currentTime)); } catch {}
        }
        highlightPassages(view);
    });

    const toolbar = node('div', undefined, 'toolbar reader-toolbar');
    view.tabs = node('div', undefined, 'tabs reader-tabs');
    view.tabs.setAttribute('role', 'group');
    view.tabs.setAttribute('aria-label', 'Recording views');
    for (const [value, label] of [['transcript', 'Transcript'], ['review', 'Review'], ['insights', 'Insights']]) {
        const control = button(label, () => {
            if (view.tab === value) return;
            clearTimeout(view.searchTimer);
            view.tab = value;
            changePage(view, 0);
        });
        control.dataset.view = value;
        view.tabs.append(control);
    }
    view.tabs.append(button('Export', () => exportDialog(id), 'reader-export'));

    view.search = node('input');
    view.search.placeholder = 'Search transcript';
    view.search.type = 'search';
    view.search.setAttribute('aria-label', 'Search transcript');
    view.search.oninput = () => {
        clearTimeout(view.searchTimer);
        view.searchTimer = setTimeout(() => {
            if (isReader(view) && !view.filters.hidden) changePage(view, 0);
        }, 250);
    };
    view.speakers = node('select');
    view.speakers.setAttribute('aria-label', 'Filter by speaker');
    view.speakers.append(node('option', 'All speakers'));
    view.speakers.options[0].value = '';
    view.speakers.onchange = () => {
        clearTimeout(view.searchTimer);
        changePage(view, 0);
    };
    view.filters = node('div', undefined, 'reader-filters');
    view.filters.append(view.search, view.speakers);

    view.analysis.setAttribute('role', 'status');
    view.analysisMessage = node('span');
    view.refresh = button('Refresh analysis', () => {
        if (!view.body.querySelector('.turn-editor')) loadRows(view, {refresh: true});
    }, 'plain');
    view.analysis.append(view.analysisMessage, view.refresh);
    view.analysis.hidden = true;
    toolbar.append(view.audio, view.tabs);
    main.append(view.duration, toolbar, view.analysis, view.filters, view.body);
    await loadRows(view);
}

function highlightPassages(view) {
    for (const passage of view.body.querySelectorAll('article[data-start]')) {
        const playing = view.audio.currentTime >= Number(passage.dataset.start)
            && view.audio.currentTime < Number(passage.dataset.end);
        passage.classList.toggle('active', playing);
    }
}

function timecode(seconds, tenths = false) {
    const ticks = tenths ? Math.round(seconds * 10) : Math.floor(seconds);
    const elapsed = tenths ? Math.floor(ticks / 10) : ticks;
    const hours = Math.floor(elapsed / 3600);
    const minutes = Math.floor(elapsed / 60) % 60;
    const pad = value => String(value).padStart(2, '0');
    const time = (hours ? hours + ':' : '') + pad(minutes) + ':' + pad(elapsed % 60);
    return tenths ? time + '.' + (ticks % 10) : time;
}

function playAt(view, start) {
    view.hasSeeked = true;
    view.audio.currentTime = start;
    view.audio.play().catch(error => {
        if (error.name !== 'AbortError') notice('Playback could not start. Use the audio controls to try again.');
    });
    highlightPassages(view);
}

function timestamp(view, start, end) {
    const label = timecode(start, true) + '–' + timecode(end, true);
    const control = button(label, () => playAt(view, start), 'timestamp');
    control.setAttribute('aria-label', 'Play ' + label);
    return control;
}

function speakerName(speaker) {
    const detected = /^SPEAKER_(\d+)$/.exec(speaker);
    return detected ? 'Speaker ' + detected[1] : speaker || 'Unknown speaker';
}

const flagLabels = {
    speaker_uncertain: 'Uncertain speaker', overlap: 'Overlapping speakers',
    chunk_boundary_review: 'Passage crosses an audio chunk boundary', recognition_uncertain: 'Uncertain wording',
    low_word_probability: 'One or more uncertain words', coarse_timing: 'Approximate timestamp',
    moss_unparsed_speaker: 'Speaker label could not be read', model_no_timestamps: 'Model did not provide timestamps',
    integrated_speaker_disagreement: 'Speaker models disagree', no_vad_overlap: 'Speech detector did not confirm this passage',
    secondary_disagreement: 'Transcription models disagree',
};

function passageDetails(turn, review) {
    const details = node('details', undefined, 'passage-details');
    if (turn.cleaned_text && turn.cleaned_text !== turn.text) {
        const label = turn.cleaning_source === 'local_llm_unverified'
            ? 'Cleaned wording · model-generated' : 'Cleaned wording';
        details.append(node('h3', label), node('p', turn.cleaned_text));
    }
    const voice = turn.prosody || {};
    const metrics = [
        ['Median pitch', voice.pitch_median_hz, ' Hz'],
        ['Recorded intensity', voice.rms_dbfs, ' dBFS'],
        ['Speech rate', voice.words_per_second, ' words/s'],
    ].filter(([, value]) => Number.isFinite(value));
    if (voice.cues?.length || metrics.length) {
        details.append(node('h3', 'Voice cues'));
        if (voice.cues?.length) details.append(node('p', voice.cues.join(' · ')));
        if (metrics.length) {
            const list = node('dl', undefined, 'voice-metrics');
            for (const [label, value, unit] of metrics) {
                const pair = node('div');
                pair.append(node('dt', label), node('dd', value + unit));
                list.append(pair);
            }
            details.append(list);
        }
    }
    if (!details.childElementCount && !(review && turn.alternatives?.length)) return null;
    details.prepend(node('summary', review && turn.alternatives?.length
        ? 'Passage details and alternate transcriptions' : 'Passage details'));
    return details;
}

function renderPassage(view, turn) {
    const passage = node('article', undefined, 'passage');
    passage.dataset.start = turn.start;
    passage.dataset.end = turn.end;
    passage.dataset.turn = turn.id;
    passage.tabIndex = -1;

    const head = node('div', undefined, 'passage-heading');
    const speaker = node('strong', speakerName(turn.speaker), 'passage-speaker');
    const time = timestamp(view, turn.start, turn.end);
    const meta = node('div', undefined, 'passage-meta');
    meta.append(time, speaker);
    if (turn.possible_expression) {
        meta.append(node('span', 'Possible expression · ' + turn.possible_expression, 'expression'));
    }
    head.append(meta, button('Edit', () => edit(view, passage, turn), 'plain passage-edit'));
    passage.append(head, node('p', turn.text, 'passage-text'));

    const review = view.tab === 'review';
    if (review && turn.flags?.length) {
        const reasons = node('ul', undefined, 'review-reasons');
        for (const flag of turn.flags) reasons.append(node('li', flagLabels[flag] || flag.replaceAll('_', ' ')));
        passage.append(reasons);
    }
    const details = passageDetails(turn, review);
    if (review && turn.alternatives?.length) {
        details.append(node('h3', 'Alternate transcriptions'));
        for (const alternative of turn.alternatives) {
            const row = node('div', undefined, 'alternate');
            if (Number.isFinite(alternative.start) && Number.isFinite(alternative.end)) {
                row.append(timestamp(view, alternative.start, alternative.end));
            }
            row.append(node('p', alternative.text || 'No text returned'));
            details.append(row);
        }
    }
    if (details) passage.append(details);
    return passage;
}

function changePage(view, offset, focus = false) {
    view.offset = offset;
    return loadRows(view, {focus});
}

function pagination(view, data) {
    const nav = node('nav', undefined, 'reader-pagination');
    nav.setAttribute('aria-label', 'Results pages');
    const {offset, total, page_size: size} = data;
    if (offset > 0) nav.append(button('Previous', () => changePage(view, Math.max(0, offset - size), true)));
    nav.append(node('small', (offset + 1) + '–' + Math.min(offset + size, total) + ' of ' + total));
    if (offset + size < total) nav.append(button('Next', () => changePage(view, offset + size, true)));
    return nav;
}

function readerChoices(view, name, choices, counts = {}) {
    const group = node('div', undefined, 'tabs reader-choices');
    group.setAttribute('role', 'group');
    group.setAttribute('aria-label', name === 'review' ? 'Review lists' : 'Insight lists');
    for (const [value, label] of choices) {
        const count = counts[value];
        const control = button(count == null ? label : label + ' (' + count + ')', () => {
            if (view[name] === value) return;
            view[name] = value;
            changePage(view, 0);
        });
        control.dataset.choice = value;
        control.setAttribute('aria-pressed', String(view[name] === value));
        group.append(control);
    }
    return group;
}

function renderTurns(view, data) {
    const selected = view.speakers.value;
    view.speakers.replaceChildren();
    const speakers = selected && !data.speakers.includes(selected) ? [...data.speakers, selected] : data.speakers;
    for (const value of ['', ...speakers]) {
        const option = node('option', value ? speakerName(value) : 'All speakers');
        option.value = value;
        view.speakers.append(option);
    }
    view.speakers.value = selected;
    const fragment = document.createDocumentFragment();
    if (view.tab === 'review') fragment.append(reviewChoices(view, data));
    for (const turn of data.rows) fragment.append(renderPassage(view, turn));
    if (data.total) fragment.append(pagination(view, data));
    else fragment.append(node('p', view.search.value || selected ? 'No matching passages'
        : view.tab === 'review' ? 'No flagged passages' : 'No speech transcribed', 'reader-empty'));
    return fragment;
}

function reviewChoices(view, data) {
    return readerChoices(view, 'review', [['flagged', 'Flagged passages'], ['gaps', 'Missed speech']], {
        flagged: data.review_count, gaps: data.gap_count,
    });
}

function renderGaps(view, data) {
    const fragment = document.createDocumentFragment();
    fragment.append(reviewChoices(view, data));
    if (data.total) fragment.append(node('p', 'These intervals contain detected speech without a transcript passage.', 'muted'));
    else fragment.append(node('p', 'No missed speech intervals detected', 'reader-empty'));
    for (const gap of data.rows) {
        const row = node('article', undefined, 'insight-item');
        row.append(timestamp(view, gap.start, gap.end), node('p', 'Speech without a transcript'));
        fragment.append(row);
    }
    if (data.total) fragment.append(pagination(view, data));
    return fragment;
}

function summaryMetric(label, value) {
    const item = node('div');
    item.append(node('dt', label), node('dd', value));
    return item;
}

function renderSpeakerTimes(data) {
    const panel = node('section', undefined, 'insights-speakers');
    panel.append(node('h2', 'Speaking time'));
    const speakers = Object.entries(data.speaker_seconds || {}).sort((a, b) => b[1] - a[1]);
    if (!speakers.length) {
        panel.append(node('p', 'No speaking time recorded', 'muted'));
        return panel;
    }
    panel.append(node('p', 'Bars show speaking time as a share of the recording. Speakers can overlap.', 'muted'));
    const list = node('ul', undefined, 'speaker-times');
    for (const [speaker, seconds] of speakers) {
        const label = node('span', speakerName(speaker));
        const duration = node('strong', timecode(seconds));
        const row = node('li');
        row.append(label);
        if (data.duration > 0) {
            const meter = node('meter');
            meter.max = data.duration;
            meter.value = seconds;
            meter.setAttribute('aria-label', speakerName(speaker) + ' share of recording');
            row.append(meter);
        }
        row.append(duration);
        list.append(row);
    }
    panel.append(list);
    return panel;
}

function emptyAnalysis(data, stage, noDetections) {
    const stages = data.optional_stage_status || {};
    switch (stages[stage] || stages.analysis) {
        case 'pending': return 'Analysis is pending.';
        case 'disabled': return 'This analysis was turned off for this recording.';
        case 'no_speech': return 'This analysis was skipped because no speech was transcribed.';
        case 'model_not_prepared': return 'This analysis was unavailable because its model was not prepared.';
        case 'failed': return 'This analysis could not finish.';
        case 'done': return noDetections;
        default: return 'This recording has no saved results for this analysis.';
    }
}

function renderAnalysisStatus(data) {
    const detail = node('details', undefined, 'analysis-details');
    detail.append(node('summary', 'Voice analysis availability'));
    const results = node('dl');
    for (const [title, stage, count] of [
        ['Voice cues', 'prosody', data.prosody_turns],
        ['Possible expressions', 'emotion', data.expression_turns],
    ]) {
        const description = count > 0 ? 'Available for ' + count + (count === 1 ? ' passage.' : ' passages.')
            : emptyAnalysis(data, stage, 'No results for individual passages.');
        results.append(summaryMetric(title, description));
    }
    detail.append(results);
    return detail;
}

async function openReference(view, ref) {
    clearTimeout(view.searchTimer);
    view.search.value = '';
    view.speakers.value = '';
    view.tab = 'transcript';
    view.offset = ref.offset;
    playAt(view, ref.start);
    await loadRows(view, {focus: ref.id});
}

function renderInsights(view, data) {
    const fragment = document.createDocumentFragment();
    const summary = node('dl', undefined, 'recording-metrics');
    summary.append(
        summaryMetric('Duration', data.duration == null ? 'Unavailable' : timecode(data.duration)),
        summaryMetric('Detected speakers', data.speaker_count ?? 'Unavailable'),
        summaryMetric('Overlapping speech', data.overlap_seconds == null ? 'Unavailable' : timecode(data.overlap_seconds, true)),
    );
    fragment.append(summary, renderSpeakerTimes(data), renderAnalysisStatus(data));
    fragment.append(readerChoices(view, 'insight', [['events', 'Sound events'], ['observations', 'Observations']]));
    const events = view.insight === 'events';
    if (data.total) fragment.append(node('p', events
        ? 'Sounds detected by the model. Source unknown.' : 'Model-generated observations. Verify them against the recording.', 'muted'));
    else fragment.append(node('p', events ? emptyAnalysis(data, 'events', 'No sound events detected.')
        : emptyAnalysis(data, 'context', 'No contextual observations recorded.'), 'reader-empty'));

    for (const item of data.rows) {
        const row = node('article', undefined, 'insight-item');
        if (events) row.append(timestamp(view, item.start, item.end), node('p', item.event));
        else {
            row.append(node('p', item.note));
            const links = node('div', undefined, 'observation-references');
            for (const ref of item.references) {
                const link = button(timecode(ref.start, true), () => openReference(view, ref), 'timestamp');
                link.setAttribute('aria-label', 'Open passage at ' + timecode(ref.start, true));
                links.append(link);
            }
            if (links.childElementCount) row.append(links);
        }
        fragment.append(row);
    }
    if (data.total) fragment.append(pagination(view, data));
    return fragment;
}

function showAnalysisStatus(view) {
    const changed = view.latestRevision && view.revision && view.latestRevision !== view.revision;
    const pending = view.analysisStatus?.analysis === 'pending';
    const paused = status.job === view.id && resumable(status);
    const editing = Boolean(view.body.querySelector('.turn-editor'));
    view.analysis.hidden = !(changed || pending);
    view.refresh.hidden = !changed;
    view.refresh.disabled = editing || view.refreshing;
    const message = changed ? (editing ? 'Updated analysis will be available when you finish editing.'
        : 'Updated analysis is available.') : paused ? 'Optional analysis is incomplete.'
        : 'Optional analysis is pending. You can read and edit the transcript now.';
    if (view.analysisMessage.textContent !== message) view.analysisMessage.textContent = message;
}

async function loadRows(view, {focus = false, refresh = false} = {}) {
    if (!isReader(view)) return;
    const request = ++view.request;
    view.refreshing = refresh;
    const isGapView = view.tab === 'review' && view.review === 'gaps';
    const isInsightView = view.tab === 'insights';
    const section = isGapView ? 'gaps' : isInsightView ? view.insight : '';
    const params = {job: view.id, offset: view.offset};
    if (section) params.section = section;
    else Object.assign(params, {
        q: view.search.value,
        speaker: view.speakers.value,
        review: view.tab === 'review' ? '1' : '0',
    });
    for (const control of view.tabs.querySelectorAll('[data-view]')) {
        control.setAttribute('aria-pressed', String(control.dataset.view === view.tab));
    }
    view.filters.hidden = Boolean(section);
    view.body.setAttribute('aria-label', view.tab === 'transcript' ? 'Transcript passages'
        : isGapView ? 'Missed speech' : isInsightView ? 'Recording insights' : 'Flagged passages');
    view.body.setAttribute('aria-busy', 'true');
    const focusedChoice = document.activeElement?.dataset.choice;
    const focusedRefresh = document.activeElement === view.refresh;
    if (!refresh) view.body.replaceChildren(node('p', 'Loading…', 'reader-empty'));
    showAnalysisStatus(view);
    try {
        const endpoint = (section ? 'insights?' : 'transcript?');
        const data = await api(endpoint + query(params));
        if (!isReader(view) || request !== view.request) return;
        if (data.total && view.offset >= data.total) {
            return changePage(view, Math.floor((data.total - 1) / data.page_size) * data.page_size, focus);
        }
        view.offset = data.offset;
        view.revision = data.revision;
        view.latestRevision = data.revision;
        view.analysisStatus = data.optional_stage_status;
        main.querySelector('h1').textContent = data.name;
        view.duration.textContent = data.duration == null ? '' : timecode(data.duration);
        view.duration.hidden = data.duration == null || isInsightView;
        const y = window.scrollY;
        view.body.replaceChildren(isGapView ? renderGaps(view, data)
            : isInsightView ? renderInsights(view, data) : renderTurns(view, data));
        highlightPassages(view);
        if (refresh) {
            window.scrollTo(0, y);
            if (focusedRefresh) view.body.focus({preventScroll: true});
        }
        if (typeof focus === 'string') {
            const passage = [...view.body.querySelectorAll('[data-turn]')].find(row => row.dataset.turn === focus);
            (passage || view.body).focus();
            (passage || view.body).scrollIntoView({block: 'start'});
        } else if (focus) {
            view.body.focus({preventScroll: true});
            if (section && !isGapView) view.body.querySelector('.reader-choices').scrollIntoView({block: 'start'});
            else window.scrollTo(0, 0);
        } else if (focusedChoice) {
            [...view.body.querySelectorAll('[data-choice]')]
                .find(control => control.dataset.choice === focusedChoice)?.focus({preventScroll: true});
        }
    } catch (err) {
        if (!isReader(view) || request !== view.request) return;
        if (refresh) notice(err.message);
        else view.body.replaceChildren(node('p', err.message, 'reader-empty'), button('Retry', () => loadRows(view)));
    } finally {
        if (isReader(view) && request === view.request) {
            view.body.removeAttribute('aria-busy');
            view.refreshing = false;
            showAnalysisStatus(view);
        }
    }
}

function edit(view, passage, turn) {
    if (view.refreshing) return;
    const currentEditor = view.body.querySelector('.turn-editor textarea');
    if (currentEditor) {
        currentEditor.focus();
        return;
    }
    passage.classList.add('turn-editor');
    passage.replaceChildren();
    const speaker = node('input');
    speaker.value = turn.speaker;
    speaker.setAttribute('aria-label', 'Speaker');
    const text = node('textarea');
    text.value = turn.text;
    text.rows = 4;
    text.setAttribute('aria-label', 'Transcript text');
    const message = node('small', 'Edits save automatically when leaving a field.');
    message.setAttribute('role', 'status');
    let saved = {speaker: turn.speaker, text: turn.text};
    let chain = Promise.resolve();
    const commit = () => {
        const next = {speaker: speaker.value, text: text.value};
        chain = chain.catch(() => {}).then(async () => {
            if (next.speaker === saved.speaker && next.text === saved.text) return;
            message.textContent = 'Saving…';
            try {
                await api('edit', {job: view.id, id: turn.id, ...next, previous: saved});
                saved = next;
                message.textContent = 'Saved';
            } catch (error) {
                message.textContent = error.message;
                throw error;
            }
        });
        chain.catch(() => {});
    };
    speaker.onchange = commit;
    text.onchange = commit;
    const done = button('Done', async () => {
        commit();
        try {
            await chain;
            if (!isReader(view) || !passage.isConnected) return;
            const updated = renderPassage(view, {...turn, ...saved});
            passage.replaceWith(updated);
            highlightPassages(view);
            if (!view.latestRevision || view.latestRevision === view.revision) {
                await loadRows(view, {focus: turn.id});
            } else updated.querySelector('.passage-edit').focus();
            showAnalysisStatus(view);
        } catch {}
    });
    const undo = button('Undo edit', () => {
        speaker.value = turn.speaker;
        text.value = turn.text;
        commit();
    });
    const actions = node('div', undefined, 'edit-actions');
    actions.append(done, undo, message);
    passage.append(speaker, text, actions);
    showAnalysisStatus(view);
    text.focus();
}

function exportDialog(id){const d=node('dialog');d.append(node('h2','Export transcript'));const sel=node('select');for(const [val,label] of [['corrected.txt','Corrected text'],['transcript.verbatim.txt','Original text'],['transcript.cleaned.txt','Cleaned text'],['transcript.enriched.txt','Enriched text'],['transcript.srt','Original subtitles (.srt)'],['transcript.vtt','Original subtitles (.vtt)'],['transcript.json','Original JSON'],['transcript.html','Original HTML'],['speakers.rttm','Speaker timing'],['conversation_analysis.md','Analysis (.md)']]){const o=node('option',label);o.value=val;sel.append(o)}d.append(sel,button('Export',()=>{const a=node('a');a.href='/api/export?'+query({job:id,file:sel.value});a.download='';a.click();d.close()},'primary'),button('Cancel',()=>d.close()));d.onclose=()=>d.remove();document.body.append(d);d.showModal()}
async function poll() {
    const view = screen === 'reader' ? readerView : null;
    const request = view?.request;
    try {
        const s = await api(view ? 'status?' + query({job: view.id}) : 'status');
        const changed = JSON.stringify([s.state, s.stage, s.completed, s.total, s.alive, s.core_ready])
            !== JSON.stringify([status.state, status.stage, status.completed, status.total, status.alive, status.core_ready]);
        status = s;
        $('headerStatus').textContent = active(s) ? 'Processing' : resumable(s) ? 'Interrupted' : '';
        if (screen === 'processing' && (changed || Date.now() / 1000 - s.last_activity > 90) && !actionBusy) renderProgress();
        if (view && isReader(view) && request === view.request) {
            view.latestRevision = s.transcript_revision;
            showAnalysisStatus(view);
        }
    } catch {
        $('headerStatus').textContent = 'Reconnecting…';
    } finally {
        setTimeout(poll, 1200);
    }
}
$('home').onclick=()=>{if(!uploading)home()};$('settings').onclick=()=>{if(!uploading)settingsScreen()};(async()=>{try{const d=await api('init');token=d.token;prefs=d.defaults;status=await api('status');if(active(status)||resumable(status)||status.state==='completed')processing();else home();poll()}catch(e){setScreen('error');title('Could not open Studio');main.append(node('p',e.message),button('Retry',()=>location.reload(),'primary'))}})();
