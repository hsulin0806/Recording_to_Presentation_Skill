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
    for key, claim in claims.items():
        where = f'claims[{key!r}]'
        field(claim, 'text', str, where)
        if field(claim, 'kind', str, where) not in KINDS:
            raise ValueError(f'{where}.kind: unknown claim kind')
        refs(claim, 'refs', where, segments, required=True)
        for name in ('owner', 'due'):
            if claim.get(name) is not None:
                field(claim, name, str, where)
    refs(review, 'summary', 'review', claims)
    for i, slide in enumerate(field(review, 'slides', list, 'review')):
        where = f'slides[{i}]'
        for name in ('title', 'notes', 'rd'):
            field(slide, name, str, where)
        refs(slide, 'claims', where, claims)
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


def page(view, title, body, css, js, views):
    policy = ("default-src 'none'; base-uri 'none'; form-action 'none'; media-src blob:; "
              f"style-src 'sha256-{signature(css)}'; " +
              (f"script-src 'sha256-{signature(js)}'" if js else "script-src 'none'"))
    nav = ' '.join(f'<a href="{v}.html"' + (' aria-current="page"' if v == view else '') +
                   f'>{v.title()}</a>' for v in views)
    code = f'<script>{js}</script>' if js else ''
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{policy}">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · {view.title()}</title>
<style>{css}</style></head><body class="{view}"><header><div class="mast"><b>Recording folio</b>
<nav aria-label="Documents">{nav}</nav></div></header><main><p class="eyebrow">{view.title()} / Recording review</p>
<h1>{escape(title)}</h1>{body}</main>{code}</body></html>
'''


def transcript_pages(segments):
    rows, lines = [], []
    for key, seg in segments.items():
        start, end = stamp(seg['start']), stamp(seg['end'])
        speaker, text = seg['speaker'], seg['text']
        rows.append(f'''<article class="segment" id="{fragment(key)}"><div class="time">
<button type="button" class="seek" data-start="{seg['start']}" aria-label="Play from {start}">{start}</button>
<span>to {end}</span></div><div><p class="speaker">{escape(speaker)}</p>
<p class="prose">{escape(text)}</p><small>{escape(key)}</small></div></article>''')
        lines.append(f'## {start} – {end} · {md(speaker)}\n\n{md(text)}\n\nSource: {md(key)}')
    controls = '''<section class="tools" aria-label="Transcript tools"><div><label for="recording">Local recording</label>
<input id="recording" type="file" accept="audio/*"><audio id="player" controls preload="metadata"></audio>
<p id="audio-status" role="status">Choose a recording to play timestamps. The file stays on this device.</p></div>
<div><label for="search">Search transcript</label><input id="search" type="search" placeholder="Words, speaker or segment ID">
<p id="matches" role="status"></p></div></section>'''
    return controls + ''.join(rows), '\n\n'.join(lines)


def claim_pair(claim, segments, link_transcript):
    kind, text = claim['kind'].title(), claim['text']
    meta = [(k.title(), claim[k]) for k in ('owner', 'due') if claim.get(k) is not None]
    links, md_links = [], []
    for ref in claim['refs']:
        time = stamp(segments[ref]['start'])
        if not link_transcript:
            links.append(time)
            md_links.append(time)
            continue
        url = 'transcript.html#' + fragment(ref)
        label = f"{ref} · {time}"
        links.append(f'<a href="{url}">{escape(label)}</a>')
        md_links.append(f'[{md(ref)} · {time}]({url})')
    metadata = ''.join(f'<span><b>{k}:</b> {escape(v)}</span>' for k, v in meta)
    html = (f'<article class="claim"><small class="kind">{kind}</small><p class="prose">{escape(text)}</p>'
            f'<div class="meta">{metadata}</div><div class="sources">Sources: {" · ".join(links)}</div></article>')
    extras = ''.join(f'  \n  **{k}:** {md(v)}' for k, v in meta)
    return html, f'- **{kind}:** {md(text)}{extras}  \n  Sources: ' + ', '.join(md_links)


def slide_pages(slides, selection):
    cards, outline = [], []
    for i, slide in enumerate(slides, 1):
        items, bullets = selection(slide['claims'])
        title = slide['title']
        panels = ''.join(f'<details><summary>{label}</summary><p class="prose">{escape(slide[k])}</p></details>'
                         for k, label in [('notes', 'Speaker notes'), ('rd', 'RD')])
        cards.append(f'<section class="slide" id="slide-{i}"><small>Slide {i:02}</small>'
                     f'<h2>{escape(title)}</h2>{items}{panels}</section>')
        outline.append(f'## {i}. {md(title)}\n\n{bullets}\n\n**Speaker notes:** {md(slide["notes"])}\n\n**RD:** {md(slide["rd"])}')
    bar = '''<div id="deck-tools" class="bar" hidden><button id="prev" aria-label="Previous slide">← Previous</button>
<span id="counter" role="status"></span><button id="next" aria-label="Next slide">Next →</button>
<button id="full">Fullscreen</button></div>'''
    return (bar + ''.join(cards), '\n\n---\n\n'.join(outline)) if cards else ('<p>No slides selected.</p>', 'No slides selected.')


def documents(t, r, only=None):
    segments, claims = validate(t, r)
    views = VIEWS if only is None else (only,)

    def selection(keys):
        pairs = [claim_pair(claims[k], segments, 'transcript' in views) for k in keys]
        return ''.join(html for html, _ in pairs), '\n\n'.join(md for _, md in pairs)

    css = (ASSETS / 'folio.css').read_text(encoding='utf-8')
    output = {}
    for view in views:
        if view == 'transcript':
            html, markdown = transcript_pages(segments)
        elif view == 'summary':
            html, markdown = (selection(r['summary']) if r['summary'] else
                              ('<p>No summary claims selected.</p>', 'No summary claims selected.'))
        elif view == 'slides':
            html, markdown = slide_pages(r['slides'], selection)
        else:
            raise ValueError(f'unknown view: {view!r}')
        js = (ASSETS / (view + '.js')).read_text(encoding='utf-8') if view != 'summary' else ''
        title = (t if view == 'transcript' else r)['title']
        output[view + '.md'] = f'# {md(title)} — {view.title()}\n\n{markdown}\n'
        output[view + '.html'] = page(view, title, html, css, js, views)
    return output


def render(transcript, review, destination, only=None):
    # Encode before touching the output directory (including Unicode errors).
    files = {k: v.encode('utf-8') for k, v in documents(read_doc(transcript), read_doc(review), only).items()}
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
    parser.add_argument('--only', choices=('summary', 'slides', 'transcript'),
                        help='write just this HTML and Markdown pair (default: all six files)')
    args = parser.parse_args()
    try:
        render(args.transcript, args.review, args.destination, args.only)
    except (ValueError, OverflowError, OSError) as exc:
        parser.exit(1, f'render: {exc}\n')


if __name__ == '__main__':
    main()
