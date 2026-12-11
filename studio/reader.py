"""Read-only projections of saved results for the local recording reader."""
from collections import defaultdict
import json
import os


TURN_PAGE_SIZE = 80
INSIGHT_PAGE_SIZE = 20


def revision(stat):
    return f'{stat.st_ino}:{stat.st_mtime_ns}'


def snapshot(path):
    with path.open(encoding='utf-8') as file:
        return json.load(file), revision(os.fstat(file.fileno()))


def page(items, offset, size):
    return dict(rows=items[offset:offset + size], total=len(items), offset=offset, page_size=size)


def recording_summary(data):
    metadata = data['metadata']
    report = data.get('review') or {}
    analysis_status = report.get('optional_stage_status') or metadata.get('optional_stage_status') or {}
    review_count = report.get('review_turns')
    if review_count is None:
        review_count = sum(bool(turn.get('flags')) for turn in data['turns'])
    return dict(
        name=metadata['source_name'],
        duration=metadata.get('duration'),
        review_count=review_count,
        gap_count=len(report.get('uncovered_speech', [])),
        optional_stage_status=analysis_status,
    )


def expression_label(item):
    raw = item.get('possible_expression') or ''
    label = raw.rsplit('/', 1)[-1].strip()
    return label if label.casefold() not in ('', '<unk>', 'unknown', 'other') else None


def transcript(data, turns, query, speaker, review, offset):
    speakers = sorted({turn['speaker'] for turn in turns})
    matches = [
        turn for turn in turns
        if (not query or query in (turn['speaker'] + ' ' + turn['text']).casefold())
        and (not speaker or turn['speaker'] == speaker)
        and (not review or turn.get('flags'))
    ]
    result = page(matches, offset, TURN_PAGE_SIZE)
    page_ids = {turn['id'] for turn in result['rows']}
    analysis = data.get('analysis') or {}
    prosody = {item['turn_id']: item for item in analysis.get('prosody', []) if item['turn_id'] in page_ids}
    expression = {
        item['turn_id']: expression_label(item)
        for item in analysis.get('emotion', []) if item['turn_id'] in page_ids
    }
    alternatives = defaultdict(list)
    for item in (data.get('review') or {}).get('alternatives', []):
        if item.get('turn_id') in page_ids:
            alternatives[item['turn_id']].append({key: item.get(key) for key in ('start', 'end', 'text')})

    result['rows'] = [
        {
            **{key: turn.get(key) for key in ('id', 'start', 'end', 'speaker', 'text', 'flags', 'cleaned_text', 'cleaning_source')},
            'possible_expression': expression.get(turn['id']),
            'prosody': {
                key: value for key, value in prosody.get(turn['id'], {}).items()
                if key in ('cues', 'pitch_median_hz', 'rms_dbfs', 'words_per_second') and value is not None
            },
            'alternatives': alternatives.get(turn['id'], []),
        }
        for turn in result['rows']
    ]
    return {**result, **recording_summary(data), 'speakers': speakers}


def insights(data, section, offset):
    report = data.get('review') or {}
    analysis = data.get('analysis') or {}
    gaps = report.get('uncovered_speech', [])
    result = {
        **recording_summary(data),
        **{key: report.get(key) for key in ('speaker_count', 'speaker_seconds', 'overlap_seconds', 'review_turns', 'note')},
    }
    if not section:
        return {**result, 'uncovered_speech': gaps}
    if section == 'gaps':
        items = sorted(gaps, key=lambda item: item['start'])
    elif section == 'events':
        items = sorted(analysis.get('events', []), key=lambda item: item['start'])
    elif section == 'observations':
        references = {
            turn['id']: dict(id=turn['id'], start=turn['start'], offset=index // TURN_PAGE_SIZE * TURN_PAGE_SIZE)
            for index, turn in enumerate(data['turns'])
        }
        items = [
            dict(note=item['note'], references=[references[ref] for ref in item['ids'] if ref in references])
            for batch in analysis.get('context', []) for item in batch.get('observations', [])
        ]
    else:
        raise ValueError('Invalid insights section')
    if section != 'gaps':
        result['prosody_turns'] = len(analysis.get('prosody', []))
        result['expression_turns'] = sum(bool(expression_label(item)) for item in analysis.get('emotion', []))
    return {**result, **page(items, offset, INSIGHT_PAGE_SIZE)}
