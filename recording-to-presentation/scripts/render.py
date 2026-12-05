#!/usr/bin/env python3
"""Render an offline reading/presentation bundle from a transcript and an editorial review."""
import argparse
import base64
import hashlib
from html import escape
import json
import math
from pathlib import Path
import re
import string

ASSETS = Path(__file__).resolve().parent / 'renderer'
KINDS = {'decision', 'proposal', 'rejected', 'open', 'action', 'recommendation', 'context'}
VIEWS = ('transcript', 'summary', 'slides')
LABELS = {'summary': '摘要', 'reading': '整理正文', 'slides': '簡報', 'transcript': '逐字稿', 'review': '錄音閱讀稿'}
KINDS_ZH = {'decision': '已決定', 'proposal': '提議', 'rejected': '已否決',
            'open': '待釐清', 'action': '行動項目', 'recommendation': '整理者建議', 'context': '背景說明'}
GENRES = {'meeting': '會議', 'lecture': '講座', 'interview': '訪談',
          'brainstorm': '腦力激盪', 'conversation': '對話', 'mixed': '混合'}
MINUTE_FIELDS = ('會議名稱', '日期', '時間', '地點', '主持人', '記錄人', '出席', '缺席')
EXCERPT_ROLES = {'key': '關鍵發言', 'earlier': '前段說法', 'clarification': '後段澄清', 'gap': '辨識缺口'}
MINUTE_GROUPS = {'decisions': ('決議事項', {'decision', 'rejected'}),
                 'proposals': ('會中建議', {'proposal'}), 'open': ('待確認事項', {'open'}),
                 'actions': ('行動項目', {'action'}), 'next': ('下次會議安排', {'context', 'decision'})}


def read_doc(path):
    def distinct(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f'duplicate JSON key: {key!r}')
            obj[key] = value
        return obj
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=distinct)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f'{path}: {exc}') from exc


def field(obj, key, typ, where):
    if not isinstance(obj, dict) or not isinstance(obj.get(key), typ):
        raise ValueError(f'{where}.{key}: expected {typ.__name__}')
    return obj[key]


def index(items, where):
    by_id = {}
    for i, item in enumerate(items):
        key = field(item, 'id', str, f'{where}[{i}]')
        if not key.strip() or key in by_id:
            raise ValueError(f'{where}[{i}].id: empty or duplicate identifier {key!r}')
        by_id[key] = item
    return by_id


def refs(obj, key, where, targets, required=False):
    values = field(obj, key, list, where)
    if required and not values:
        raise ValueError(f'{where}.{key}: at least one source is required')
    for i, ref in enumerate(values):
        if not isinstance(ref, str) or ref not in targets:
            raise ValueError(f'{where}.{key}[{i}]: unknown reference {ref!r}')


def validate(transcript, review):
    field(transcript, 'title', str, 'transcript')
    field(review, 'title', str, 'review')
    if 'deck_title' in review:
        field(review, 'deck_title', str, 'review')
    segments = index(field(transcript, 'segments', list, 'transcript'), 'segments')
    claims = index(field(review, 'claims', list, 'review'), 'claims')
    for key, seg in segments.items():
        where = f'segments[{key!r}]'
        for name in ('speaker', 'text'):
            field(seg, name, str, where)
        for name in ('start', 'end'):
            n = seg.get(name)
            if type(n) not in (int, float) or n < 0 or not math.isfinite(n):
                raise ValueError(f'{where}.{name}: expected finite nonnegative seconds')
        if seg['end'] < seg['start']:
            raise ValueError(f'{where}.end: precedes start')
    positions = {ref: i for i, ref in enumerate(segments)}
    for key, claim in claims.items():
        where = f'claims[{key!r}]'
        field(claim, 'text', str, where)
        if field(claim, 'kind', str, where) not in KINDS:
            raise ValueError(f'{where}.kind: unknown claim kind')
        refs(claim, 'refs', where, segments, required=True)
        if 'excerpts' in claim:
            last = -1
            for part in field(claim, 'excerpts', list, where):
                if not isinstance(part, dict) or set(part) != {'role', 'refs'}:
                    raise ValueError(f'{where}.excerpts: expected role and refs only')
                role = field(part, 'role', str, where)
                if role not in EXCERPT_ROLES:
                    raise ValueError(f'{where}.excerpts: unknown role')
                refs(part, 'refs', where, set(claim['refs']), required=True)
                keys = part['refs']
                pos = [positions[k] for k in keys]
                if pos[0] <= last or pos != list(range(pos[0], pos[0]+len(pos))):
                    raise ValueError(f'{where}.excerpts: expected disjoint ordered continuous rows')
                if any(segments[k]['speaker'].startswith('系統註記') != (role == 'gap') for k in keys):
                    raise ValueError(f'{where}.excerpts: system annotations must be separate from speech')
                last = pos[-1]
        for name in ('owner', 'due'):
            if claim.get(name) is not None:
                field(claim, name, str, where)
    refs(review, 'summary', 'review', claims)
    for i, slide in enumerate(field(review, 'slides', list, 'review')):
        where = f'slides[{i}]'
        for name in ('title', 'notes', 'rd'):
            field(slide, name, str, where)
        refs(slide, 'claims', where, claims)
    if 'reading' in review:
        reading = field(review, 'reading', dict, 'review')
        if field(reading, 'genre', str, 'reading') not in GENRES:
            raise ValueError('reading.genre: unknown genre')
        if not field(reading, 'audience', str, 'reading').strip():
            raise ValueError('reading.audience: expected nonempty text')

        def paragraphs(obj, key, where):
            values = field(obj, key, list, where)
            if not values:
                raise ValueError(f'{where}.{key}: at least one paragraph is required')
            for i, paragraph in enumerate(values):
                location = f'{where}.{key}[{i}]'
                if not field(paragraph, 'text', str, location).strip():
                    raise ValueError(f'{location}.text: expected nonempty text')
                refs(paragraph, 'claims', location, claims, required=True)

        paragraphs(reading, 'overview', 'reading')
        if 'minutes' in reading:
            minutes = field(reading, 'minutes', dict, 'reading')
            if reading['genre'] != 'meeting' or set(minutes) != {'header', *MINUTE_GROUPS}:
                raise ValueError('reading.minutes: expected meeting with header and all follow-up groups')
            for label, item in field(minutes, 'header', dict, 'minutes').items():
                if label not in MINUTE_FIELDS or not isinstance(item, dict):
                    raise ValueError('minutes.header: unknown field or invalid entry')
                if set(item) == {'user'} and field(item, 'user', str, label).strip():
                    continue
                if (set(item) != {'claim'} or field(item, 'claim', str, label) not in claims
                        or claims[item['claim']]['kind'] != 'context'):
                    raise ValueError(f'minutes.header.{label}: expected user value or context claim')
            for group, (_, kinds) in MINUTE_GROUPS.items():
                refs(minutes, group, 'minutes', claims)
                if any(claims[k]['kind'] not in kinds for k in minutes[group]):
                    raise ValueError(f'minutes.{group}: incompatible claim kind')
        sections = index(field(reading, 'sections', list, 'reading'), 'reading.sections')
        if not sections:
            raise ValueError('reading.sections: at least one section is required')
        for key, section in sections.items():
            where = f'reading.sections[{key!r}]'
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', key):
                raise ValueError(f'{where}.id: expected simple ASCII identifier')
            if not field(section, 'title', str, where).strip():
                raise ValueError(f'{where}.title: expected nonempty text')
            paragraphs(section, 'paragraphs', where)
    return segments, claims


def fragment(key):
    # Keep conventional IDs readable. Encode arbitrary IDs injectively into a
    # separate namespace, safe for HTML, Markdown destinations, and file: URLs.
    if re.fullmatch(r's[0-9]+', key):
        return key
    return 'segment-' + base64.urlsafe_b64encode(key.encode()).decode().rstrip('=')


def stamp(seconds):
    whole = int(seconds)
    millis = round((seconds - whole) * 1000)
    h, rem = divmod(whole + millis // 1000, 3600)
    m, s = divmod(rem, 60)
    base = f'{h:d}:{m:02}:{s:02}' if h else f'{m:02}:{s:02}'
    return base + (f'.{millis % 1000:03}'.rstrip('0') if millis % 1000 else '')


# Entities prevent raw HTML, Markdown punctuation, bare URLs/emails and user
# newlines from introducing links, directives, headings or lists in prose.
_MD_TOKEN = re.compile(r"(?P<plain>[';,]|(?<=\w)-(?=\w)|(?<=\d):(?=\d)|:(?=\s)|(?<=:\d\d)\.(?=\s|$)|(?<!\d)\.(?=\s|$))"
                       + '|[' + re.escape(string.punctuation) + ']')


def md(text):
    def literal(match):
        return match.group('plain') or f'&#{ord(match[0])};'
    return '<br>'.join(_MD_TOKEN.sub(literal, line) for line in text.splitlines())


def signature(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def page(view, title, body, css, js, views, standalone=False, labels=LABELS):
    # Hash exactly the inline bytes, including escaping HTML's script end delimiter.
    js = re.sub(r'</script', r'<\\/script', js, flags=re.I)
    policy = ("default-src 'none'; base-uri 'none'; form-action 'none'; media-src blob:; "
              f"style-src 'sha256-{signature(css)}'; " +
              (f"script-src 'sha256-{signature(js)}'" if js else "script-src 'none'"))
    nav = ' '.join(f'<a href="{("#" + v) if standalone else (v + ".html")}"' +
                   (' aria-current="page"' if v == view else '') +
                   f'>{escape(labels[v])}</a>' for v in views)
    eyebrow = labels[view]
    if standalone and labels['reading'] == '會議結果':
        eyebrow = '整理標題' if title.startswith('整理標題｜') else ''
        title = title.removeprefix('整理標題｜')
    kicker = f'<p class="eyebrow">{escape(eyebrow)}</p>' if eyebrow else ''
    code = f'<script>{js}</script>' if js else ''
    return f'''<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{policy}">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · {escape(labels[view])}</title>
<style>{css}</style></head><body class="{view}"><header><div class="mast"><b>錄音閱讀稿</b>
<nav aria-label="文件導覽">{nav}</nav></div></header><main>{kicker}
<h1>{escape(title)}</h1>{body}</main>{code}</body></html>
'''


def transcript_pages(segments):
    rows, lines = [], []
    for key, seg in segments.items():
        start, end = stamp(seg['start']), stamp(seg['end'])
        speaker, text = seg['speaker'], seg['text']
        rows.append(f'''<article class="segment" id="{fragment(key)}" tabindex="-1"><div class="time">
<button type="button" class="seek" data-start="{seg['start']}" aria-label="從 {start} 播放">{start}</button>
<span>至 {end}</span></div><div><p class="speaker">{escape(speaker)}</p>
<p class="prose">{escape(text)}</p><small>{escape(key)}</small></div></article>''')
        lines.append(f'## {start} – {end} · {md(speaker)}\n\n{md(text)}\n\n來源：{md(key)}')
    controls = '''<section class="tools" aria-label="逐字稿工具"><div><label for="recording">選取本機錄音</label>
<input id="recording" type="file" accept="audio/*"><audio id="player" controls preload="metadata"></audio>
<p id="audio-status" role="status">選取錄音後可依時間戳播放；檔案留在本機，不會上傳。</p></div>
<div><label for="search">搜尋逐字稿</label><input id="search" type="search" placeholder="文字、說話者或片段 ID">
<p id="matches" role="status"></p></div></section>'''
    return controls + ''.join(rows), '\n\n'.join(lines)


def excerpt_sources(claim, segments, positions):
    def time_link(keys):
        start = stamp(segments[keys[0]]['start'])
        end = stamp(max(segments[k]['end'] for k in keys))
        return f'<a href="#{fragment(keys[0])}">{start}–{end}</a>'

    parts, selected = [], set()
    for part in claim['excerpts']:
        keys = part['refs']; selected.update(keys)
        gap = part['role'] == 'gap'
        label = '系統註記，非發言' if gap else '自動逐字稿，未人工核實'
        words = ' '.join(segments[k]['text'] for k in keys)
        parts.append(f'<div class="key-excerpt"><b>{EXCERPT_ROLES[part["role"]]}</b> · {time_link(keys)}'
                     f'<br><small>{label}</small><p>{escape(words)}</p></div>')
    runs = []
    for k in sorted(set(claim['refs']) - selected, key=positions.__getitem__):
        if not runs or positions[k] != positions[runs[-1][-1]] + 1:
            runs.append([])
        runs[-1].append(k)
    context = ('<div class="sources">其他引用：' + ' · '.join(map(time_link, runs)) + '</div>') if runs else ''
    return ''.join(parts) + context


def claim_pair(claim, segments, link_transcript, standalone=False, minute_action=False, fold_sources=True, positions=None):
    kind, text = KINDS_ZH[claim['kind']], claim['text']
    meta = [(label, claim[k]) for k, label in (('owner', '負責人'), ('due', '期限')) if claim.get(k) is not None]
    if minute_action:
        meta = [('負責人', claim.get('owner') or '未指定'), ('期限', claim.get('due') or '未訂')]
    links, md_links = [], []
    for ref in claim['refs']:
        time = stamp(segments[ref]['start'])
        if not link_transcript:
            links.append(time)
            md_links.append(time)
            continue
        url = ('#' if standalone else 'transcript.html#') + fragment(ref)
        label = f"{ref} · {time}"
        links.append(f'<a href="{url}">{escape(label)}</a>')
        md_links.append(f'[{md(ref)} · {time}]({url})')
    metadata = ''.join(f'<span><b>{k}:</b> {escape(v)}</span>' for k, v in meta)
    sources = f'<div class="sources">來源：{" · ".join(links)}</div>'
    if standalone and claim.get('excerpts'):
        sources = excerpt_sources(claim, segments, positions)
    if fold_sources:
        sources = f'<details class="source-fold"><summary>查看來源</summary>{sources}</details>'
    html = (f'<article class="claim"><small class="kind">{kind}</small><p class="prose">{escape(text)}</p>'
            f'<div class="meta">{metadata}</div>{sources}</article>')
    extras = ''.join(f'  \n  **{k}:** {md(v)}' for k, v in meta)
    return html, f'- **{kind}：** {md(text)}{extras}  \n  來源：' + ', '.join(md_links)


def slide_pages(slides, selection):
    cards, outline = [], []
    for i, slide in enumerate(slides, 1):
        items, bullets = selection(slide['claims'])
        title = slide['title']
        notes = [(label, slide[k]) for k, label in [('notes', '講者備註'), ('rd', '研發備註')] if slide[k].strip()]
        panels = ''.join(f'<details><summary>{label}</summary><p class="prose">{escape(text)}</p></details>' for label, text in notes)
        cards.append(f'<section class="slide" id="slide-{i}" tabindex="-1"><small>第 {i} 頁</small>'
                     f'<h2>{escape(title)}</h2>{items}{panels}</section>')
        outline.append(f'## {i}. {md(title)}\n\n{bullets}' + ''.join(f'\n\n**{label}：** {md(text)}' for label, text in notes))
    bar = '''<div id="deck-tools" class="bar" hidden><button id="deck-mode" aria-pressed="false">開始逐頁播放</button>
<button id="prev" aria-label="上一頁" hidden>← 上一頁</button>
<span id="counter" role="status"></span><button id="next" aria-label="下一頁" hidden>下一頁 →</button>
<button id="full">全螢幕</button></div>'''
    return (bar + ''.join(cards), '\n\n---\n\n'.join(outline)) if cards else ('<p>未選取簡報內容。</p>', '未選取簡報內容。')


def reading_pages(reading, selection, standalone=False):
    if reading is None:
        return '<p>舊格式：未提供整理正文</p>', '舊格式：未提供整理正文'
    genre, audience = GENRES[reading['genre']], reading['audience']
    note = '正文由整理者撰寫；引用可供查核，不代表段落語意已經驗證。'
    html = [f'<p class="reading-meta">{genre} · 適合讀者：{escape(audience)}</p>', f'<p class="reading-note">{note}</p>']
    markdown = [f'{genre} · 適合讀者：{md(audience)}', note]

    def paragraphs(values):
        for paragraph in values:
            evidence, evidence_md = selection(paragraph['claims'], fold_sources=False)
            html.append(f'<div class="reading-paragraph"><p class="prose">{escape(paragraph["text"])}</p>'
                        f'<details class="evidence"><summary>查看依據</summary>{evidence}</details></div>')
            markdown.append(md(paragraph['text']) + '\n\n依據：\n\n' + evidence_md)

    minutes = reading.get('minutes')
    def heading(title):
        html.append('<h3>' + escape(title) + '</h3>')
        markdown.append('## ' + md(title))

    if minutes is not None:
        meta_html, meta_md = html, markdown
        html, markdown = [], []
        if not standalone:
            heading('會議結果')
        paragraphs(reading['overview'])
        html.extend(meta_html); markdown.extend(meta_md)
    else:
        paragraphs(reading['overview'])
    if minutes is not None and minutes['header']:
        heading('會議基本資料')
        for label in MINUTE_FIELDS:
            item = minutes['header'].get(label)
            if item is None:
                continue
            if 'user' in item:
                value = item['user'] + '（使用者提供，非錄音依據）'
                html.append(f'<p><b>{label}：</b>{escape(value)}</p>'); markdown.append(label + '：' + md(value))
            else:
                h, m = selection([item['claim']]); html.append(f'<p><b>{label}：</b></p>' + h); markdown.append(label + '：\n\n' + m)

    for section in reading['sections']:
        html.append(f'<section class="reading-section" id="reading-section-{section["id"]}"><h3>{escape(section["title"])}</h3>')
        markdown.append('## ' + md(section['title']))
        paragraphs(section['paragraphs'])
        html.append('</section>')
    if minutes is not None:
        unknown = []
        for key, (title, _) in MINUTE_GROUPS.items():
            if minutes[key]:
                heading(title)
                h, m = selection(minutes[key], minute_action=(key == 'actions'))
                html.append(h); markdown.append(m)
            else:
                unknown.append({'decisions':'正式決議', 'actions':'已承接的工作'}.get(key, title))
        if unknown:
            note = '錄音未確認：' + '、'.join(unknown) + '。'
            html.append('<p>' + note + '</p>'); markdown.append(note)
    return ''.join(html), '\n\n'.join(markdown)


def documents(t, r, only=None, layout='standalone'):
    """Return one offline review.html, legacy split six files, or an exact --only pair.

    Reading validates structure/references only, not the author's interpretation.
    Split intentionally retains the original three views without reading prose.
    """
    if layout not in ('standalone', 'split'):
        raise ValueError(f'unknown layout: {layout!r}')
    if only is not None and only not in (*VIEWS, 'reading'):
        raise ValueError(f'unknown view: {only!r}')
    segments, claims = validate(t, r)
    positions = {ref: i for i, ref in enumerate(segments)}
    if only == 'reading' and 'reading' not in r:
        raise ValueError('reading selection requires review.reading')
    standalone = only is None and layout == 'standalone'
    views = ('reading', 'summary', 'slides', 'transcript') if standalone else (VIEWS if only is None else (only,))
    meeting = standalone and 'minutes' in r.get('reading', {})
    labels = dict(LABELS, slides=r.get('deck_title', '').strip() or LABELS['slides'])
    if meeting:
        labels.update(reading='會議結果', summary='重點與依據')
    summary = r['summary']
    if meeting:
        covered = {k for paragraph in r['reading']['overview'] for k in paragraph['claims']}
        summary = [k for k in summary if k not in covered]
        if not summary:
            views = tuple(v for v in views if v != 'summary')

    def selection(keys, minute_action=False, fold_sources=True):
        pairs = [claim_pair(claims[k], segments, 'transcript' in views, standalone, minute_action, fold_sources, positions) for k in keys]
        return ''.join(html for html, _ in pairs), '\n\n'.join(markdown for _, markdown in pairs)

    css = (ASSETS / 'folio.css').read_text(encoding='utf-8')
    output, sections, scripts = {}, [], []
    for view in views:
        if view == 'transcript':
            html, markdown = transcript_pages(segments)
        elif view == 'summary':
            html, markdown = (selection(summary) if summary else
                              ('<p>未選取摘要內容。</p>', '未選取摘要內容。'))
        elif view == 'reading':
            html, markdown = reading_pages(r.get('reading'), selection, standalone)
        else:
            html, markdown = slide_pages(r['slides'], selection)
        js = (ASSETS / (view + '.js')).read_text(encoding='utf-8') if view in ('slides', 'transcript') else ''
        if standalone:
            sections.append(f'<section class="document-section {view}-content" id="{view}" tabindex="-1"><h2>{escape(labels[view])}</h2>{html}</section>')
            scripts.append(js)
        else:
            title = (t if view == 'transcript' else r)['title']
            output[view + '.md'] = f'# {md(title)} — {md(labels[view])}\n\n{markdown}\n'
            output[view + '.html'] = page(view, title, html, css, js, views, labels=labels)
    if standalone:
        output['review.html'] = page('review', r['title'], ''.join(sections), css, '\n'.join(scripts), views, True, labels)
    return output


def render(transcript, review, destination, only=None, layout='standalone'):
    # Encode before touching the output directory (including Unicode errors).
    files = {k: v.encode('utf-8') for k, v in documents(read_doc(transcript), read_doc(review), only, layout).items()}
    destination.mkdir(parents=True, exist_ok=False)
    created = []
    try:
        for name, data in files.items():
            path = destination / name
            with path.open('xb') as handle:
                created.append(path)
                handle.write(data)
    except BaseException:
        for path in created:
            path.unlink()
        destination.rmdir()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('transcript', type=Path, metavar='TRANSCRIPT.json')
    parser.add_argument('review', type=Path, metavar='REVIEW.json')
    parser.add_argument('destination', type=Path, metavar='NEW_OUTPUT_DIR')
    parser.add_argument('--only', choices=(*VIEWS, 'reading'),
                        help='write exactly this HTML and Markdown pair, overriding layout')
    parser.add_argument('--layout', choices=('standalone', 'split'), default='standalone',
                        help='standalone: one review.html (default); split: legacy six files without reading')
    args = parser.parse_args()
    try:
        render(args.transcript, args.review, args.destination, args.only, args.layout)
    except (ValueError, OverflowError, OSError) as exc:
        parser.exit(1, f'render: {exc}\n')


if __name__ == '__main__':
    main()
