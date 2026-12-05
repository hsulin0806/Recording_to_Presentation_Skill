#!/usr/bin/env python3
"""Self-contained renderer contracts; all content is 虛構測試, not editorial evaluation.

Run: python -m unittest discover -s scripts -p test_render.py -v
Optional real Firefox checks (stdlib WebDriver client, installed binaries only):
RUN_BROWSER_TESTS=1 python -m unittest discover -s scripts -p test_render.py -v
"""
import copy
from contextlib import contextmanager
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import warnings
from unittest import mock
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import wave

import render

SCRATCH = Path(os.environ.get('TMPDIR') or tempfile.gettempdir())
SCRATCH.mkdir(parents=True, exist_ok=True)


def fixture(genre='lecture'):
    """Hand-authored fixtures test preservation, never an AI's unseen-audio accuracy."""
    examples = {
        'lecture': ('概念與推導', '這是虛構測試講座，解釋模型假設，沒有待辦。', [
            ('context', '模型是假設下的近似，不是觀測本身。'),
            ('context', '推導例子用於說明假設如何限制適用範圍。')],
            [('概念架構', '先說明模型與觀測的差異。'), ('推導例子', '再用例子解釋適用範圍，沒有產生行動承諾。')]),
        'interview': ('個人經驗與限制', '這是虛構測試訪談，只呈現受訪者的單一觀點。', [
            ('context', '受訪者認為遠距工作有幫助，這是個人經驗。'),
            ('open', '這份訪談不能推出所有工作者的普遍結論。')],
            [('受訪者的經驗', '受訪者描述自己的遠距工作經驗。'), ('觀點邊界', '單一觀點不是普遍結論，也不是共同決議。')]),
        'brainstorm': ('構想與淘汰理由', '這是虛構測試腦力激盪，提議後來遭否決。', [
            ('proposal', '一度提議設置自動提醒。'), ('rejected', '後來因干擾過多而否決提醒構想。')],
            [('最初構想', '一度提出自動提醒，但不是已採納的方案。'), ('否決與保留空間', '後來否決提醒構想，沒有負責人、期限或執行承諾。')]),
        'mixed': ('教學與討論交錯', '這是虛構測試混合錄音，先講解概念再交換意見。', [
            ('context', '先示範如何區分測量與推論。'), ('open', '討論仍未釐清哪種量測方式較合適。')],
            [('教學脈絡', '先以示範介紹測量與推論的差異。'), ('討論中的疑問', '後續問題仍未解決，不應變成已決定的任務。')]),
    }
    title, overview, facts, sections = examples[genre]
    t = {'title': '虛構測試錄音', 'private_nonce': 'PRIVATE_JSON_NOT_DELIVERED', 'segments': [
        {'id': f's{i}', 'start': i - 1, 'end': i, 'speaker': '虛構講者',
         'text': f'虛構測試逐字原文{i}：{text}'} for i, (_, text) in enumerate(facts, 1)]}
    r = {'title': '虛構測試：' + title, 'claims': [
        {'id': f'c{i}', 'kind': kind, 'text': text, 'refs': [f's{i}'], 'owner': None, 'due': None}
        for i, (kind, text) in enumerate(facts, 1)], 'summary': ['c1'], 'slides': [
            {'title': '虛構測試投影片一', 'claims': ['c1'], 'notes': '虛構測試講者備註一', 'rd': '虛構測試研發備註一'},
            {'title': '虛構測試投影片二', 'claims': ['c2'], 'notes': '虛構測試講者備註二', 'rd': '虛構測試研發備註二'}],
         'reading': {'genre': genre, 'audience': '虛構測試讀者',
                     'overview': [{'text': overview, 'claims': ['c1', 'c2']}],
                     'sections': [{'id': f'topic-{i}', 'title': name,
                                   'paragraphs': [{'text': text, 'claims': [f'c{i}']}]}
                                  for i, (name, text) in enumerate(sections, 1)]}}
    return t, r


class HTML(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.tags, self.ids, self.hrefs, self.text = [], [], [], []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        if 'href' in attrs:
            self.hrefs.append(attrs['href'])

    def handle_data(self, data):
        self.text.append(data)


class RendererTests(unittest.TestCase):
    def test_curated_correction_gap_fallback_and_scope(self):
        t, r = fixture()
        t['segments'].append(dict(id='g', start=2, end=4, speaker='系統註記（非發言）', text='虛構缺口，不是發言。'))
        c = r['claims'][0]
        c['refs'] = ['s1','s2','g']
        before = render.documents(t,r)['review.html']
        scoped = {view:render.documents(t,r,only=view) for view in ('summary','slides','reading','transcript')}
        split = render.documents(t,r,layout='split')
        c['excerpts'] = [dict(role=k, refs=[v]) for k,v in [('earlier','s1'),('clarification','s2'),('gap','g')]]
        html = render.documents(t,r)['review.html']
        self.assertNotIn('class="key-excerpt"', before)
        self.assertIn('後段澄清</b> · <a href="#s2">00:01–00:02',html)
        self.assertIn('辨識缺口</b> · <a href="#segment-Zw">00:02–00:04',html)
        self.assertIn('系統註記，非發言</small>',html)
        self.assertEqual(scoped,{v:render.documents(t,r,only=v) for v in scoped})
        self.assertEqual(split,render.documents(t,r,layout='split'))
        c['excerpts'] = [dict(role='gap',refs=['g'])]
        self.assertIn('其他引用：<a href="#s1">00:00–00:02</a>',render.documents(t,r)['review.html'])
        for bad in ([dict(role='key',refs=['g'])], [dict(role='gap',refs=['s1'])],
                    [dict(role='key',refs=['s1','g'])], [dict(role='key',refs=['missing'])],
                    [dict(role='key',refs=['s2']),dict(role='earlier',refs=['s1'])],
                    [dict(role='key',refs=['s1'],text='虛構自填引述')]):
            c['excerpts'] = bad
            with self.assertRaises(ValueError): render.documents(t,r)

    def setUp(self):
        self.t, self.r = fixture()
        self.temp = tempfile.TemporaryDirectory(prefix='render-test-', dir=SCRATCH)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tp, self.rp = self.root / 't.json', self.root / 'r.json'
        self.tp.write_text(json.dumps(self.t), encoding='utf-8')
        self.rp.write_text(json.dumps(self.r), encoding='utf-8')

    def test_default_single_file_native_content_and_reachable_hrefs(self):
        docs = render.documents(self.t, self.r)
        self.assertEqual(set(docs), {'review.html'})
        source = docs['review.html']
        dom = HTML(source)
        self.assertEqual(len(dom.ids), len(set(dom.ids)))
        for anchor in ('summary', 'reading', 'slides', 'transcript'):
            self.assertIn(anchor, dom.ids)
        self.assertTrue(dom.hrefs)
        for href in dom.hrefs:
            self.assertTrue(href.startswith('#'), href)
            self.assertIn(href[1:], dom.ids)
        self.assertNotIn('transcript.html', source)
        self.assertIn('<html lang="zh-Hant">', source)
        self.assertNotIn('PRIVATE_JSON_NOT_DELIVERED', source)
        self.assertNotIn('application/json', source)
        for tag, attrs in dom.tags:
            self.assertNotIn('src', attrs)  # no network or embedded recording
            if tag in ('article', 'section'):
                self.assertNotIn('hidden', attrs)  # no-JS prose, slides and transcript
        self.assertIn('查看依據', source)
        self.assertLess(source.index('id="reading"'), source.index('id="summary"'))
        text = ''.join(dom.text)
        for paragraph in self.r['reading']['overview']:
            self.assertIn(paragraph['text'], text)
        for seg in self.t['segments']:
            self.assertIn(seg['text'], text)
        self.assertLess(source.index(self.r['reading']['overview'][0]['text']), source.index('reading-section-topic-1'))

    def test_csp_hashes_match_exact_inline_bytes(self):
        source = render.documents(self.t, self.r)['review.html']
        for tag, kind in (('style', 'style'), ('script', 'script')):
            blocks = re.findall(f'<{tag}>(.*?)</{tag}>', source, flags=re.S)
            self.assertEqual(len(blocks), 1)
            self.assertIn(f"{kind}-src 'sha256-{render.signature(blocks[0])}'", source)
        self.assertIn("default-src 'none'", source)
        self.assertIn('media-src blob:', source)
        escaped = render.page('summary', 'x', '', '', 'const x = "</ScRiPt><img>";', ('summary',))
        self.assertEqual(len(re.findall(r'</script>', escaped, re.I)), 1)
        self.assertIn(r'<\/script><img>', escaped)

    def test_each_genre_preserves_authored_structure(self):
        for genre in ('lecture', 'interview', 'brainstorm', 'mixed'):
            with self.subTest(genre=genre):
                t, r = fixture(genre)
                before = copy.deepcopy((t, r))
                docs = render.documents(t, r)
                body = docs['review.html']
                self.assertIn(r['reading']['overview'][0]['text'], body)
                for section in r['reading']['sections']:
                    self.assertIn(section['title'], body)
                    self.assertIn(section['paragraphs'][0]['text'], body)
                self.assertEqual((t, r), before)
                self.assertNotIn('行動項目', body)
                self.assertNotIn('負責人:', body)
                self.assertNotIn('期限:', body)

    def meeting_fixture(self):
        base = Path(render.__file__).resolve().parents[1] / 'templates'
        return tuple(render.read_doc(base / ('meeting-' + name + '.json')) for name in ('transcript', 'review'))

    def test_minutes_preserve_order_sources_and_status(self):
        t, r = self.meeting_fixture()
        docs = render.documents(t, r, only='reading')
        for ext in ('md', 'html'):
            text = docs['reading.' + ext]
            headings = ['會議結果', '會議基本資料', '為什麼先整理對照表？', '決議事項', '會中建議', '待確認事項', '行動項目']
            positions = [text.index(f'<h3>{h}</h3>' if ext == 'html' else f'## {h}\n') for h in headings]
            self.assertEqual(positions, sorted(positions))
            self.assertIn('使用者提供，非錄音依據', text)
            self.assertNotIn('未提供或未確認：', text)
            self.assertNotIn('缺席', text)
            self.assertNotIn('週五上午', text)
            self.assertNotIn('改用新編號', text[positions[3]:positions[4]])
            self.assertIn('未指定', text[positions[6]:])
            self.assertIn('未訂', text[positions[6]:])
            self.assertEqual(text.count('錄音未確認：下次會議安排。'), 1)
        self.assertNotIn('虛構館員', ''.join(render.documents(t, r, only='summary').values()))
        r['reading']['minutes']['header'] = {}
        self.assertNotIn('<h3>會議基本資料', render.documents(t, r)['review.html'])
        del r['reading']['minutes']
        self.assertNotIn('<h3>會議基本資料', render.documents(t, r)['review.html'])

    def test_deck_title_and_optional_notes(self):
        t, r = fixture()
        for extra in ({}, {'deck_title': '  '}):
            page = render.documents(t, dict(r, **extra))['review.html']
            self.assertIn('href="#slides">簡報</a>', page)
            self.assertIn('<h2>簡報</h2>', page)
        r['deck_title'] = '<回顧> & 限制'
        r['slides'][0].update(notes=' ', rd='')
        h = render.documents(t, r)['review.html']
        self.assertIn('href="#slides">&lt;回顧&gt; &amp; 限制</a>', h)
        self.assertIn('<h2>&lt;回顧&gt; &amp; 限制</h2>', h)
        self.assertEqual(h.count('<summary>講者備註</summary>'), 1)
        self.assertEqual(h.count('<summary>研發備註</summary>'), 1)
        scoped = render.documents(t, r, only='slides')
        self.assertEqual(scoped['slides.md'].count('**講者備註：**'), 1)
        self.assertNotIn('回顧', render.documents(t, r, only='transcript')['transcript.html'])
        self.assertNotIn('<回顧>', scoped['slides.html'])
        r['deck_title'] = []
        with self.assertRaises(ValueError): render.documents(t, r)

    def test_minutes_results_first_and_no_duplicate_summary(self):
        t, r = self.meeting_fixture()
        html = render.documents(t, r)['review.html']
        self.assertIn('<h2>會議結果</h2><div class="reading-paragraph">', html)
        self.assertIn('<p class="eyebrow">整理標題</p>', html)
        self.assertNotIn('href="#summary"', html)
        self.assertIn('保留舊清單', render.documents(t, r, only='summary')['summary.html'])
        r['summary'].append('impact')
        html = render.documents(t, r)['review.html']
        section = html.split('id="summary"', 1)[1].split('</section>', 1)[0]
        self.assertIn('重點與依據', section)
        self.assertIn('仍待查明', section)
        self.assertNotIn('保留舊清單', section)

    def test_minutes_reject_incompatible_claims_and_provenance(self):
        t, r = self.meeting_fixture()
        for group in ('decisions', 'actions', 'next'):
            bad = copy.deepcopy(r); bad['reading']['minutes'][group] = ['change']
            with self.assertRaisesRegex(ValueError, group): render.documents(t, bad)
        for entry in ({'user': ''}, {'claim': 'missing'}, {'claim': 'change'}, {'user':'A','claim':'place'}):
            bad = copy.deepcopy(r); bad['reading']['minutes']['header']['出席'] = entry
            with self.assertRaises(ValueError): render.documents(t, bad)
        r['reading']['genre'] = 'interview'
        with self.assertRaisesRegex(ValueError, 'minutes'): render.documents(t, r)

    def test_reading_is_not_semantically_certified_or_rewritten(self):
        paragraph = self.r['reading']['overview'][0]
        paragraph['text'] = '整理者建議：虛構測試，不保證這段與引用語意相符。'
        self.r['claims'][0]['kind'] = 'recommendation'
        source = render.documents(self.t, self.r)['review.html']
        self.assertIn(paragraph['text'], source)
        self.assertIn('不代表段落語意已經驗證', source)
        # Structural validation intentionally cannot classify the author's prose.
        paragraph['text'] = '虛構測試：刻意不附語意標記，驗證器不應假裝理解它。'
        render.validate(self.t, self.r)

    def test_legacy_review_and_six_file_split(self):
        del self.r['reading']
        self.assertIn('舊格式：未提供整理正文', render.documents(self.t, self.r)['review.html'])
        with self.assertRaisesRegex(ValueError, 'requires review.reading'):
            render.documents(self.t, self.r, only='reading')
        split = render.documents(self.t, self.r, layout='split')
        self.assertEqual(set(split), {view + ext for view in render.VIEWS for ext in ('.md', '.html')})
        self.assertIn('transcript.html#s1', split['summary.html'])
        self.assertNotIn('整理正文', ''.join(split.values()))

    def test_only_pairs_exact_and_no_excluded_content(self):
        for layout in ('standalone', 'split'):
            for view in (*render.VIEWS, 'reading'):
                with self.subTest(layout=layout, view=view):
                    docs = render.documents(self.t, self.r, only=view, layout=layout)
                    self.assertEqual(set(docs), {view + '.md', view + '.html'})
                    source = ''.join(docs.values())
                    if view != 'transcript':
                        self.assertNotIn('虛構測試逐字原文', source)
                        self.assertNotIn('transcript.html', source)
                        self.assertIn('00:00', source)
                        self.assertNotIn('id="recording"', source)
                        if view != 'slides':
                            self.assertNotIn('<script>', source)
                    if view != 'slides':
                        self.assertNotIn('虛構測試投影片', source)
                        self.assertNotIn('虛構測試講者備註', source)
                        self.assertNotIn('虛構測試研發備註', source)
                    if view != 'reading':
                        self.assertNotIn(self.r['reading']['overview'][0]['text'], source)
                    dom = HTML(docs[view + '.html'])
                    self.assertEqual(dom.hrefs, [view + '.html'])

    def test_reading_validation_failures(self):
        invalid = [
            (('reading',), None), (('reading', 'genre'), 'webinar'), (('reading', 'genre'), []),
            (('reading', 'audience'), '  '), (('reading', 'audience'), False),
            (('reading', 'overview'), []), (('reading', 'overview'), {}),
            (('reading', 'overview', 0, 'text'), ''), (('reading', 'overview', 0, 'text'), 1),
            (('reading', 'overview', 0, 'claims'), []),
            (('reading', 'overview', 0, 'claims'), ['unknown']),
            (('reading', 'overview', 0, 'claims'), [True]),
            (('reading', 'sections'), []), (('reading', 'sections'), None),
            (('reading', 'sections', 0, 'id'), ''),
            (('reading', 'sections', 0, 'id'), '../x'),
            (('reading', 'sections', 0, 'id'), 'x" onclick="bad'),
            (('reading', 'sections', 0, 'id'), 'topic-2'),
            (('reading', 'sections', 0, 'title'), '\n'),
            (('reading', 'sections', 0, 'paragraphs'), []),
            (('reading', 'sections', 0, 'paragraphs', 0, 'claims'), ['missing']),
        ]
        for path, value in invalid:
            with self.subTest(path=path, value=value):
                r = copy.deepcopy(self.r)
                obj = r
                for key in path[:-1]:
                    obj = obj[key]
                obj[path[-1]] = value
                with self.assertRaises(ValueError):
                    render.documents(self.t, r)

    def test_unknown_references_old_schema_still_rejected(self):
        for which in ('claim', 'summary', 'slide'):
            r = copy.deepcopy(self.r)
            if which == 'claim':
                r['claims'][0]['refs'] = ['missing']
            elif which == 'summary':
                r['summary'] = ['missing']
            else:
                r['slides'][0]['claims'] = ['missing']
            with self.subTest(which=which), self.assertRaises(ValueError):
                render.validate(self.t, r)

    def test_timestamps_carry_and_invalid_numbers(self):
        for seconds, expected in ((59.9996, '01:00'), (3599.9996, '1:00:00'),
                                  (60.125, '01:00.125'), (0, '00:00'), (1.1, '00:01.1')):
            self.assertEqual(render.stamp(seconds), expected)
        for value in (True, False, float('nan'), float('inf'), -float('inf'), -1, '1', None):
            for field in ('start', 'end'):
                t = copy.deepcopy(self.t)
                t['segments'][0][field] = value
                with self.subTest(value=value, field=field), self.assertRaises(ValueError):
                    render.validate(t, self.r)
        self.t['segments'][0]['end'] = 0
        self.t['segments'][0]['start'] = 1
        with self.assertRaises(ValueError):
            render.validate(self.t, self.r)

    def test_escaping_html_markdown_and_arbitrary_segment_ids(self):
        attack = '</ScRiPt><img src=x onerror="bad()"> [evil](javascript:bad)\n# heading\n- list & <b>x</b>'
        self.t['title'] = self.r['title'] = attack
        self.t['segments'][0].update(id=attack, speaker=attack, text=attack)
        self.r['claims'][0].update(text=attack, refs=[attack], owner=attack, due=attack)
        self.r['slides'][0].update(title=attack, notes=attack, rd=attack)
        self.r['reading']['audience'] = attack
        self.r['reading']['overview'][0]['text'] = attack
        self.r['reading']['sections'][0]['title'] = attack
        source = render.documents(self.t, self.r)['review.html']
        dom = HTML(source)
        self.assertEqual([tag for tag, _ in dom.tags].count('script'), 1)
        self.assertNotIn('img', [tag for tag, _ in dom.tags])
        for _, attrs in dom.tags:
            self.assertFalse(any(key.startswith('on') for key in attrs))
        self.assertIn(attack, ''.join(dom.text))
        for href in dom.hrefs:
            self.assertIn(href[1:], dom.ids)
        for view in (*render.VIEWS, 'reading'):
            markdown = render.documents(self.t, self.r, only=view)[view + '.md']
            for literal in ('<img', '</ScRiPt>', '[evil](', '\n# heading', '\n- list'):
                self.assertNotIn(literal, markdown)
        keys = ['s1', 'segment-czE', 'slides', 'reading-section-topic-1', attack, '中文 / #']
        self.assertEqual(len({render.fragment(key) for key in keys}), len(keys))

    def test_duplicate_json_keys_at_all_levels(self):
        for data in ('{"x":1,"x":2}', '{"nested":{"x":1,"x":2}}'):
            self.tp.write_text(data, encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'duplicate JSON key'):
                render.read_doc(self.tp)

    def test_invalid_api_options(self):
        for kwargs in ({'only': 'all'}, {'only': ''}, {'layout': 'other'}):
            with self.assertRaises(ValueError):
                render.documents(self.t, self.r, **kwargs)

    def test_render_default_split_only_and_no_overwrite(self):
        cases = [({}, {'review.html'}), ({'layout': 'split'},
                 {v + ext for v in render.VIEWS for ext in ('.md', '.html')})]
        cases += [({'only': view}, {view + '.md', view + '.html'}) for view in (*render.VIEWS, 'reading')]
        for i, (options, expected) in enumerate(cases):
            dest = self.root / str(i)
            render.render(self.tp, self.rp, dest, **options)
            self.assertEqual({p.name for p in dest.iterdir()}, expected)
            before = {p.name: p.read_bytes() for p in dest.iterdir()}
            with self.assertRaises(FileExistsError):
                render.render(self.tp, self.rp, dest, **options)
            self.assertEqual({p.name: p.read_bytes() for p in dest.iterdir()}, before)

    def test_write_failure_removes_partial_files_and_directory(self):
        original = Path.open
        count = 0

        @contextmanager
        def failing_open(path, mode='r', *args, **kwargs):
            nonlocal count
            with original(path, mode, *args, **kwargs) as handle:
                if mode == 'xb':
                    count += 1
                    if count == 2:
                        def partial(data):
                            handle.write(data[:10])
                            raise OSError('simulated disk full')
                        yield mock.Mock(write=partial)
                        return
                yield handle

        dest = self.root / 'partial'
        with mock.patch.object(Path, 'open', failing_open):
            with self.assertRaisesRegex(OSError, 'simulated disk full'):
                render.render(self.tp, self.rp, dest, layout='split')
        self.assertEqual(count, 2)
        self.assertFalse(dest.exists())

    def test_invalid_or_unencodable_input_creates_no_destination(self):
        for reading in (None, {'bad': 'shape'}):
            self.r['reading'] = reading
            self.rp.write_text(json.dumps(self.r), encoding='utf-8')
            dest = self.root / 'invalid'
            with self.assertRaises(ValueError):
                render.render(self.tp, self.rp, dest)
            self.assertFalse(dest.exists())
        self.t, self.r = fixture()
        self.r['reading']['overview'][0]['text'] = '\ud800'
        self.rp.write_text(json.dumps(self.r), encoding='utf-8')
        with self.assertRaises(UnicodeError):
            render.render(self.tp, self.rp, self.root / 'encoding')
        self.assertFalse((self.root / 'encoding').exists())

    def test_cli_real_execution(self):
        script = Path(render.__file__)
        for i, args in enumerate(([], ['--layout', 'split'], ['--only', 'summary'], ['--only', 'reading'])):
            dest = self.root / f'cli-{i}'
            result = subprocess.run([sys.executable, str(script), str(self.tp), str(self.rp), str(dest), *args],
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(list(dest.iterdir())), 6 if i == 1 else 1 if i == 0 else 2)
        result = subprocess.run([sys.executable, str(script), str(self.tp), str(self.rp), str(self.root / 'cli-3')],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 1)
        self.assertIn('render:', result.stderr)


@unittest.skipUnless(os.environ.get('RUN_BROWSER_TESTS') == '1', 'set RUN_BROWSER_TESTS=1 for installed Firefox')
class BrowserTests(unittest.TestCase):
    """Real local file/CSP/JS checks; no browser package, network service or real audio."""
    @classmethod
    def setUpClass(cls):
        driver = os.environ.get('GECKODRIVER') or shutil.which('geckodriver')
        browser = os.environ.get('FIREFOX_BINARY') or shutil.which('firefox')
        if not driver or not browser:
            raise unittest.SkipTest('Firefox/geckodriver not installed')
        cls.temp = tempfile.TemporaryDirectory(prefix='render-browser-', dir=SCRATCH)
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        cls.base = f'http://127.0.0.1:{port}'
        log = (cls.root / 'driver.log').open('wb')
        cls.addClassCleanup(log.close)
        cls.driver = subprocess.Popen([driver, '--host', '127.0.0.1', '--port', str(port),
                                       '--profile-root', str(cls.root)], stdout=log, stderr=log,
                                      env={**os.environ, 'TMPDIR': str(SCRATCH), 'MOZ_HEADLESS': '1'})
        cls.addClassCleanup(cls.stop_driver)
        deadline = time.monotonic() + 30
        while True:
            try:
                cls.request('GET', '/status')
                break
            except (URLError, ConnectionError):
                if cls.driver.poll() is not None:
                    raise RuntimeError((cls.root / 'driver.log').read_text())
                if time.monotonic() >= deadline:
                    raise RuntimeError('geckodriver did not start: ' + (cls.root / 'driver.log').read_text())
                time.sleep(.1)
        started = cls.request('POST', '/session', {'capabilities': {'alwaysMatch': {
            'browserName': 'firefox', 'moz:firefoxOptions': {'binary': browser, 'args': ['-headless']}}}})
        cls.session = started['sessionId']
        cls.browser_pid = started['capabilities']['moz:processID']
        cls.addClassCleanup(cls.end_session)

    @classmethod
    def request(cls, method, path, data=None) -> Any:
        payload = None if data is None else json.dumps(data).encode()
        req = Request(cls.base + path, data=payload, method=method,
                      headers={'Content-Type': 'application/json'})
        try:
            with urlopen(req, timeout=90 if method == 'DELETE' else 45) as response:
                result = json.load(response)
        except HTTPError as exc:
            with exc:
                message = exc.read().decode()
            raise RuntimeError(message) from exc
        value = result.get('value')
        if isinstance(value, dict) and 'error' in value:
            raise RuntimeError(value)
        return value

    @classmethod
    def stop_driver(cls):
        cls.driver.terminate()
        try:
            cls.driver.wait(timeout=10)
        except subprocess.TimeoutExpired:
            cls.driver.kill()
            cls.driver.wait(timeout=10)

    @classmethod
    def end_session(cls):
        cls.request('POST', '/session/' + cls.session + '/url', {'url': 'about:blank'})
        try:
            cls.request('DELETE', '/session/' + cls.session)
        except RuntimeError as exc:
            # Some installed Firefox/geckodriver pairs lose the final quit reply.
            # Accept only that known error AND an independently verified exit.
            if 'Failed to decode response from marionette' not in str(exc):
                raise
            process = Path(f'/proc/{cls.browser_pid}/stat')
            if not sys.platform.startswith('linux') or (process.exists() and process.read_text().rsplit(') ', 1)[1].split()[0] != 'Z'):
                raise
            warnings.warn('WebDriver quit reply failed; Firefox exit (absent/zombie PID) verified: ' + str(exc), RuntimeWarning)

    def js(self, script, *args):
        return self.request('POST', f'/session/{self.session}/execute/sync', {'script': script, 'args': args})

    def open(self, path):
        self.request('POST', f'/session/{self.session}/url', {'url': path.as_uri()})

    def setUp(self):
        self.t, self.r = fixture()
        self.path = self.root / 'review.html'
        self.path.write_text(render.documents(self.t, self.r)['review.html'], encoding='utf-8')
        self.open(self.path)

    def test_copied_file_and_no_js_fallback(self):
        copied = self.root / 'isolated' / 'copy.html'
        copied.parent.mkdir(exist_ok=True)
        shutil.copyfile(self.path, copied)
        self.open(copied)
        self.assertEqual(self.js('return [...document.querySelectorAll(".slide")].filter(x=>!x.hidden).length'), 2)
        self.assertEqual(self.js('return document.getElementById("deck-tools").hidden'), False)
        self.assertEqual(self.js('return document.getElementById("matches").textContent'), '顯示 2 / 2 段')
        nojs = self.root / 'no-js.html'
        nojs.write_text(re.sub(r'<script>.*?</script>', '', self.path.read_text(), flags=re.S), encoding='utf-8')
        self.open(nojs)
        result = self.js('return [...document.querySelectorAll(".slide,.segment,.reading-paragraph")].map(x=>getComputedStyle(x).display)')
        self.assertEqual(len(result), 7)
        self.assertNotIn('none', result)
        self.assertTrue(self.js('return document.body.textContent.includes(arguments[0])', self.r['reading']['overview'][0]['text']))

    def test_search_deeplink_opens_ancestors_and_focuses_target(self):
        self.assertTrue(self.js('return [...document.querySelectorAll(".sources")].every(e => e.closest("details:not([open])"))'))
        self.assertFalse(self.js('return !!document.querySelector("details.evidence details, details.source-fold .meta, details.source-fold .prose")'))
        self.js('''const search=document.getElementById('search'); search.value='NO_MATCH_虛構';
search.dispatchEvent(new Event('input')); const target=document.getElementById('s2');
const details=document.createElement('details'); target.before(details); details.append(target);
location.hash='#s2';''')
        self.assertEqual(self.js('return document.getElementById("search").value'), '')
        self.assertFalse(self.js('return document.getElementById("s2").hidden'))
        self.assertTrue(self.js('return document.getElementById("s2").parentElement.open'))
        self.assertEqual(self.js('return document.activeElement.id'), 's2')
        # Same fragment is clickable again after search hides that source.
        self.js('''const search=document.getElementById('search'); search.value='NO_MATCH';
search.dispatchEvent(new Event('input')); document.querySelector('a[href="#s2"]').click();''')
        self.assertFalse(self.js('return document.getElementById("s2").hidden'))

    def test_opt_in_deck_keyboard_scope_and_source_return(self):
        self.js('document.getElementById("deck-mode").click()')
        self.assertTrue(self.js('return document.getElementById("slide-2").hidden'))
        self.js('''const el=document.getElementById('search'); el.focus();
el.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));''')
        self.assertTrue(self.js('return document.getElementById("slide-2").hidden'))
        self.js('''const el=document.getElementById('reading'); el.focus();
el.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));''')
        self.assertTrue(self.js('return document.getElementById("slide-2").hidden'))
        self.js('''const el=document.getElementById('deck-mode'); el.focus();
el.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));''')
        self.assertFalse(self.js('return document.getElementById("slide-2").hidden'))
        self.js('document.querySelector("#slide-2 a").click()')
        self.assertEqual(self.js('return document.activeElement.id'), 's2')
        self.assertEqual(self.js('return document.getElementById("deck-mode").getAttribute("aria-pressed")'), 'false')
        self.assertEqual(self.js('return [...document.querySelectorAll(".slide")].filter(x=>!x.hidden).length'), 2)
        self.js('document.getElementById("deck-mode").click(); location.hash="#slide-1";')
        self.assertFalse(self.js('return document.getElementById("slide-1").hidden'))
        self.assertEqual(self.js('return document.activeElement.id'), 'slide-1')

    def test_local_blob_audio_seek_errors_and_replacement(self):
        wav = self.root / 'synthetic.wav'
        with wave.open(str(wav), 'wb') as sound:
            sound.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
            sound.writeframes(b'\x00\x00' * 24000)
        element = self.request('POST', f'/session/{self.session}/element', {'using': 'css selector', 'value': '#recording'})
        element_id = element['element-6066-11e4-a52e-4f735466cecf']
        self.request('POST', f'/session/{self.session}/element/{element_id}/value', {'text': str(wav)})
        deadline = time.monotonic() + 10
        while self.js('return document.getElementById("player").readyState') < 1:
            if time.monotonic() > deadline:
                self.fail('synthetic WAV did not load')
            time.sleep(.05)
        self.assertTrue(self.js('return document.getElementById("player").src.startsWith("blob:")'))
        self.js('location.hash="#s2"')
        self.assertAlmostEqual(self.js('return document.getElementById("player").currentTime'), 1, places=1)
        self.js('''const b=document.querySelector('#s2 .seek'); b.dataset.start='999'; b.click();''')
        self.assertIn('超出', self.js('return document.getElementById("audio-status").textContent'))
        self.js('document.getElementById("player").dispatchEvent(new Event("error"))')
        self.assertIn('無法播放', self.js('return document.getElementById("audio-status").textContent'))
        first = self.js('return document.getElementById("player").src')
        self.request('POST', f'/session/{self.session}/element/{element_id}/value', {'text': str(wav)})
        self.assertNotEqual(self.js('return document.getElementById("player").src'), first)


if __name__ == '__main__':
    unittest.main()
