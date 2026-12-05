"""Fictional black-box renderer fixtures; run directly or with unittest discovery."""
import copy
import json
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'recording-to-presentation/scripts/render.py'
TRANSCRIPT = {'title': 'Design review', 'segments': [
    {'id': 's1', 'start': 0, 'end': 1.25, 'speaker': 'Mina', 'text': 'Try amber.'},
    {'id': 's2', 'start': 1.25, 'end': 4, 'speaker': '李', 'text': 'Keep the blue cover.'}]}
REVIEW = {'title': 'Cover selection', 'claims': [
    {'id': 'c1', 'kind': 'rejected', 'text': 'Amber was ruled out.', 'refs': ['s1', 's2']},
    {'id': 'c2', 'kind': 'action', 'text': 'Print the blue proof.', 'refs': ['s2'],
     'owner': '李', 'due': 'Friday'},
    {'id': 'c3', 'kind': 'context', 'text': 'Not selected for publication.', 'refs': ['s1']}],
    'summary': ['c2', 'c1'], 'slides': [
        {'title': 'Next step', 'claims': ['c2'], 'notes': 'Bring the sample.', 'rd': 'Proof stock'},
        {'title': 'Other options', 'claims': ['c1'], 'notes': '', 'rd': ''}]}


class Tags(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.tags = []
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def attrs(self, name):
        return [attrs for tag, attrs in self.tags if tag == name]


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.out = self.root / 'new bundle'
        self.t = copy.deepcopy(TRANSCRIPT)
        self.r = copy.deepcopy(REVIEW)

    def run_cli(self, *options, raw=None):
        t, r = self.root / 'record.json', self.root / 'review.json'
        t.write_text(json.dumps(self.t) if raw is None else raw, encoding='utf-8')
        r.write_text(json.dumps(self.r), encoding='utf-8')
        return subprocess.run([sys.executable, str(SCRIPT), str(t), str(r), str(self.out), *options],
                              cwd=self.root, capture_output=True, timeout=10)

    def generate(self, *options):
        run = self.run_cli(*options)
        self.assertEqual(run.returncode, 0, run.stderr)
        return {p.name: p.read_text(encoding='utf-8') for p in self.out.iterdir()}

    def test_only_summary_discloses_selected_claims_and_plain_timestamps(self):
        self.r['slides'][0]['claims'].append('c3')  # slide-only claim
        docs = self.generate('--only', 'summary')
        self.assertEqual(set(docs), {'summary.md', 'summary.html'})
        for name, text in docs.items():
            for visible in ('Print the blue proof', '已否決', 'Friday', '00:00', '00:01.25'):
                self.assertIn(visible, text, name)
            for private in ('Try amber', 'Mina', 'Design review', 'Next step', 'Bring the sample',
                            'Proof stock', 'Not selected for publication', 'transcript.html', 'slides.html'):
                self.assertNotIn(private, text, name)
        self.assertFalse(Tags(docs['summary.html']).attrs('script'))
        self.assertNotIn('](', docs['summary.md'])

        # Changing excluded inputs must not change even hidden or encoded output.
        self.t['segments'][0].update(text='Different words', speaker='Another speaker')
        self.r['claims'][2]['text'] = 'Different excluded claim'
        self.r['slides'] = []
        self.out = self.root / 'second summary'
        self.assertEqual(docs, self.generate('--only', 'summary'))

    def test_only_slides_or_transcript_is_standalone(self):
        for view in ('slides', 'transcript'):
            with self.subTest(view=view):
                self.out = self.root / view
                docs = self.generate('--only', view)
                self.assertEqual(set(docs), {view + '.html', view + '.md'})
                for text in docs.values():
                    self.assertNotIn('summary.html', text)
                    self.assertIn('00:01.25', text)
                    if view == 'slides':
                        self.assertIn('Bring the sample', text)
                        self.assertNotIn('Try amber', text)
                        self.assertNotIn('transcript.html', text)
                    else:
                        self.assertIn('Try amber', text)
                        self.assertNotIn('Print the blue proof', text)
                        self.assertNotIn('slides.html', text)

    def test_invalid_scope_does_not_create_destination(self):
        self.assertNotEqual(self.run_cli('--only', 'other').returncode, 0)
        self.assertFalse(self.out.exists())

    def test_scoped_render_refuses_existing_destination(self):
        self.out.mkdir()
        marker = self.out / 'summary.md'
        marker.write_bytes(b'approved')
        self.assertNotEqual(self.run_cli('--only', 'summary').returncode, 0)
        self.assertEqual(list(self.out.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b'approved')

    def test_review_drives_all_six_documents(self):
        docs = self.generate('--layout', 'split')
        self.assertEqual(set(docs), {f'{stem}.{ext}' for stem in ['slides', 'summary', 'transcript']
                                     for ext in ['html', 'md']})
        for ext in ['html', 'md']:
            summary = docs['summary.' + ext]
            self.assertLess(summary.index('Print the blue proof'), summary.index('Amber was ruled out'))
            for stem in ['summary', 'slides']:
                text = docs[stem + '.' + ext]
                for word in ['李', 'Friday', 'Print the blue proof', 'Amber was ruled out']:
                    self.assertIn(word, text)
                self.assertIn('已否決', text)
                self.assertNotIn('Not selected for publication', text)
                self.assertNotIn('Try amber', text)
            for word in ['Bring the sample', 'Proof stock']:
                self.assertIn(word, docs['slides.' + ext])
            self.assertIn('Try amber', docs['transcript.' + ext])
        targets = {attrs.get('id') for _, attrs in Tags(docs['transcript.html']).tags}
        for stem in ['summary', 'slides']:
            hrefs = [a['href'] for a in Tags(docs[stem + '.html']).attrs('a') if 'transcript.html#' in a['href']]
            self.assertEqual(len(hrefs), 3)
            self.assertEqual(len(set(hrefs)), 2)
            for href in hrefs:
                self.assertIn(href.split('#')[1], targets)
                self.assertIn(href, docs[stem + '.md'])

    def test_plain_prose_and_all_editorial_kinds_survive_projection(self):
        kinds = ['decision', 'proposal', 'rejected', 'open', 'action', 'recommendation', 'context']
        prose = "It's 4:15, not 4:30. Please double-check."
        ref = 'section /<étape>#1'
        self.t['segments'][0]['id'] = ref
        self.r['claims'] = [dict(id=k, kind=k, text=prose, refs=[ref], owner=None, due=None) for k in kinds]
        self.r.update(summary=kinds, slides=[])
        docs = self.generate('--layout', 'split')
        self.assertEqual(docs['summary.md'].count(prose), len(kinds))
        for label in ('已決定', '提議', '已否決', '待釐清', '行動項目', '整理者建議', '背景說明'):
            self.assertIn('**' + label + '：**', docs['summary.md'])
        self.assertNotIn('Owner:', docs['summary.md'])
        links = [a['href'] for a in Tags(docs['summary.html']).attrs('a') if '#' in a['href']]
        self.assertEqual(len(set(links)), 1)
        self.assertRegex(links[0], r'^transcript\.html#[\w-]+$')
        self.assertIn(links[0].split('#')[1], [a['id'] for a in Tags(docs['transcript.html']).attrs('article')])

    def test_existing_destination_is_never_reused(self):
        self.out.mkdir()
        self.assertNotEqual(self.run_cli().returncode, 0)
        self.assertEqual(list(self.out.iterdir()), [])
        marker = self.out / 'transcript.md'
        marker.write_bytes(b'keep')
        self.assertNotEqual(self.run_cli().returncode, 0)
        self.assertEqual(marker.read_bytes(), b'keep')
        self.assertEqual(list(self.out.iterdir()), [marker])

    def test_rejects_invalid_contract_before_creating_output(self):
        cases = [ ('t', ['segments', 0, 'speaker'], None), ('t', ['segments', 1, 'id'], 's1'),
                  ('t', ['segments', 0, 'start'], -1), ('t', ['segments', 0, 'start'], True),
                  ('t', ['segments', 0, 'end'], float('inf')), ('t', ['segments', 1, 'end'], 0),
                  ('r', ['claims', 1, 'id'], 'c1'), ('r', ['claims', 1, 'owner'], 123),
                  ('r', ['claims', 0, 'kind'], 'fact'), ('r', ['claims', 0, 'refs'], ['missing']),
                  ('r', ['claims', 0, 'refs'], []), ('r', ['summary'], 'c1'), ('r', ['summary'], ['bad']),
                  ('r', ['slides', 0, 'claims'], ['bad']), ('r', ['slides', 0], {'title': 'missing fields'}),
                  ('r', ['slides', 0, 'rd'], None), ('r', ['title'], []) ]
        for doc, path, val in cases:
            with self.subTest(path=path, value=val):
                self.t, self.r = copy.deepcopy(TRANSCRIPT), copy.deepcopy(REVIEW)
                obj = getattr(self, doc)
                for key in path[:-1]:
                    obj = obj[key]
                obj[path[-1]] = val
                run = self.run_cli()
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(str(path[-1]).encode(), run.stderr)
                self.assertNotIn(b'Traceback', run.stderr)
                self.assertFalse(self.out.exists())
        self.assertNotEqual(self.run_cli(raw='{').returncode, 0)
        self.assertFalse(self.out.exists())

    def test_untrusted_content_remains_text_and_assets_are_offline(self):
        sample = 'Literal </script><img src=x>\n# heading ![look](https://example.invalid/x) `code`'
        self.t['segments'][0]['text'] = self.r['title'] = self.r['claims'][0]['text'] = sample
        self.r['slides'][0].update(notes=sample, rd=sample, title=sample)
        docs = self.generate('--layout', 'split')
        for name, content in docs.items():
            if name.endswith('.md'):
                for raw in ['<img', '\n# heading', '![look](', '</script>']:
                    self.assertNotIn(raw, content)
                continue
            tags = Tags(content)
            self.assertFalse(tags.attrs('img'))
            self.assertIn('&lt;img', content)
            for tag, attrs in tags.tags:
                self.assertFalse(any(key.startswith('on') for key in attrs))
                self.assertNotIn('src', attrs)
                href = attrs.get('href', '')
                self.assertNotRegex(href, r'^(?:[a-z]+:|//)')
            self.assertIn('Content-Security-Policy', content)
        transcript = Tags(docs['transcript.html'])
        self.assertEqual({'file', 'search'}, {a['type'] for a in transcript.attrs('input')})
        self.assertTrue(transcript.attrs('audio'))
        self.assertEqual(len(Tags(docs['slides.html']).attrs('details')), 4)

    def test_default_is_one_document_with_authored_reading(self):
        self.r['reading'] = {
            'genre': 'brainstorm', 'audience': '虛構測試讀者',
            'overview': [{'text': '虛構測試：封面討論保留藍色方案。', 'claims': ['c1', 'c2']}],
            'sections': [{'id': 'options', 'title': '虛構測試：選項與最後狀態',
                          'paragraphs': [{'text': '虛構測試：琥珀色提案被否決，接著準備藍色樣張。',
                                          'claims': ['c1', 'c2']}]}]}
        docs = self.generate()
        self.assertEqual(set(docs), {'review.html'})
        source = docs['review.html']
        self.assertLess(source.index('id="reading"'), source.index('id="summary"'))
        self.assertIn(self.r['reading']['sections'][0]['paragraphs'][0]['text'], source)
        dom = Tags(source)
        targets = {attrs.get('id') for _, attrs in dom.tags}
        for anchor in dom.attrs('a'):
            self.assertTrue(anchor['href'].startswith('#'))
            self.assertIn(anchor['href'][1:], targets)
        self.assertIn('Try amber.', source)
        self.assertIn('Bring the sample.', source)


if __name__ == '__main__':
    unittest.main()
