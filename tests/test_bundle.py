"""Portable integration check: synthetic proposal rejected, owner and due unset."""
import json
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote, urlsplit

SKILL = Path(__file__).resolve().parents[1] / 'recording-to-presentation'

class Inspect(HTMLParser):
    def __init__(self):
        super().__init__(); self.ids = set(); self.links = []; self.text = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if 'id' in a: self.ids.add(a['id'])
        if tag == 'a' and a.get('href'): self.links.append(a['href'])
    def handle_data(self, data): self.text.append(data)

class Acceptance(unittest.TestCase):
    def test_rejected_proposal_in_all_review_views(self):
        t = SKILL/'templates/transcript.json'; r = SKILL/'templates/review.json'
        review = json.loads(r.read_text('utf8')); transcript = json.loads(t.read_text('utf8'))
        self.assertEqual([v['kind'] for v in review['claims']], ['rejected','open'])
        self.assertIsNone(review['claims'][1]['owner']); self.assertIsNone(review['claims'][1]['due'])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'結果'; subprocess.run([sys.executable,str(SKILL/'scripts/render.py'),str(t),str(r),str(out),'--layout','split'],check=True)
            self.assertEqual({p.name for p in out.iterdir()},{base+'.'+ext for base in ('summary','slides','transcript') for ext in ('md','html')})
            views={}
            for page in ('transcript','slides','summary'):
                h=Inspect();h.feed((out/(page+'.html')).read_text('utf8'));views[page]=h
                md=(out/(page+'.md')).read_text('utf8')
                expected=[s['text'] for s in transcript['segments']] if page=='transcript' else [c['text'] for c in review['claims']]
                for text in expected:
                    self.assertIn(text, ''.join(h.text)); self.assertIn(text,md)
            for page in ('slides','summary'):
                refs=[urlsplit(url) for url in views[page].links if urlsplit(url).path.endswith('transcript.html') and urlsplit(url).fragment]
                self.assertTrue(refs,page+' missing evidence links')
                self.assertTrue(all(unquote(u.fragment) in views['transcript'].ids for u in refs))

if __name__=='__main__': unittest.main()
