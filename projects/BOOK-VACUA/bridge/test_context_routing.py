import copy, hashlib, unittest
from bridge_core import Denied
from context_routing import find_context, validate_routing_packet, category_for

def fixture():
    texts = {'canon/BRAIN.md': '## Law\nRules\n## Index\nBOOK-VACUA\n## BOOK-VACUA\nFacts\n', 'canon/BOOK-VACUA-TRUSTED-INJECTIONS.md': 'Rules', 'projects/BOOK-VACUA/WORKING-BIBLE.md': 'Continuity', 'contexts/BOOK-VACUA/characters/VACUA.md': '# Vacua\nOrdinary life', 'contexts/BOOK-VACUA/conflicts/REVIEW.md': '# Review\nOrdinary life'}
    return {'schema_version': 1, 'project_id': 'BOOK-VACUA', 'repository': 'KingVacua/VacuaInterval', 'commit': 'b'*40, 'freshness': 'DEPLOYMENT_SNAPSHOT_NOT_LIVE_HEAD_CHECK', 'records': {p: {'text': t, 'blob_sha': 'a'*40, 'projection_sha256': hashlib.sha256(t.encode()).hexdigest(), 'projection': 'LAW_INDEX_BOOK_VACUA' if p=='canon/BRAIN.md' else 'WHOLE_TEXT'} for p,t in texts.items()}}

class RoutingTests(unittest.TestCase):
    def setUp(self): self.p=fixture()
    def test_topic(self): self.assertEqual(find_context(self.p,'ordinary')['total_matches'],2)
    def test_path(self): self.assertEqual(find_context(self.p,'characters/VACUA.md')['matches'][0]['category'],'characters')
    def test_category(self): self.assertEqual(find_context(self.p,'ordinary','conflicts')['total_matches'],1)
    def test_no_match(self): self.assertEqual(find_context(self.p,'missing')['matches'],[])
    def test_literal(self): self.assertEqual(find_context(self.p,'.*')['matches'],[])
    def test_query_validation(self):
        for q in ('',' ',None,True,'x'*257,' '.join(['a']*17)):
            with self.subTest(q=q),self.assertRaises(Denied): find_context(self.p,q)
    def test_category_validation(self):
        for c in ('other',[],True):
            with self.assertRaises(Denied): find_context(self.p,'ordinary',c)
    def test_pagination_validation(self):
        for n in (-1,True,'0',0.5,99):
            with self.assertRaises(Denied): find_context(self.p,'ordinary',offset=n)
        for n in (0,11,True,0.5):
            with self.assertRaises(Denied): find_context(self.p,'ordinary',limit=n)
    def test_pages(self):
        a=find_context(self.p,'ordinary',limit=1);b=find_context(self.p,'ordinary',offset=a['next_offset'])
        self.assertEqual(len(a['matches'])+len(b['matches']),2);self.assertIsNone(b['next_offset'])
    def test_ties(self):
        paths=[r['path'] for r in find_context(self.p,'ordinary')['matches']];self.assertEqual(paths,sorted(paths))
    def test_deterministic(self):
        p=copy.deepcopy(self.p);p['records']=dict(reversed(list(p['records'].items())))
        self.assertEqual(find_context(p,'ORDINARY'),find_context(self.p,'ordinary'))
    def test_unicode(self): self.assertEqual(find_context(self.p,'ｏｒｄｉｎａｒｙ')['total_matches'],2)
    def test_partial_provenance(self):
        result=find_context(self.p,'ordinary');self.assertEqual(result['snapshot_commit'],self.p['commit'])
        for r in result['matches']:
            self.assertFalse(r['content_complete']);self.assertLessEqual(len(r['excerpt']),400)
            self.assertEqual(hashlib.sha256(r['excerpt'].encode()).hexdigest(),r['selection_sha256'])
    def test_scope(self):
        for path in ('contexts/OTHER/sources/a.md','contexts/BOOK-VACUA/../OTHER/a.md'):
            p=copy.deepcopy(self.p);p['records'][path]=copy.deepcopy(next(iter(p['records'].values())))
            with self.assertRaises(Denied): find_context(p,'ordinary')
    def test_tamper(self):
        self.p['records']['projects/BOOK-VACUA/WORKING-BIBLE.md']['text']='changed'
        with self.assertRaises(Denied): find_context(self.p,'ordinary')
    def test_projection(self):
        self.p['records']['projects/BOOK-VACUA/WORKING-BIBLE.md']['projection']='BAD'
        with self.assertRaises(Denied): validate_routing_packet(self.p)
    def test_record_size(self):
        r=self.p['records']['projects/BOOK-VACUA/WORKING-BIBLE.md'];r['text']='x'*262145;r['projection_sha256']=hashlib.sha256(r['text'].encode()).hexdigest()
        with self.assertRaises(Denied): validate_routing_packet(self.p)
    def test_total_size(self):
        for i in range(9):
            text='x'*262144;self.p['records'][f'contexts/BOOK-VACUA/sources/{i}.md']={'text':text,'projection':'WHOLE_TEXT','blob_sha':'a'*40,'projection_sha256':hashlib.sha256(text.encode()).hexdigest()}
        with self.assertRaises(Denied): validate_routing_packet(self.p)
    def test_mappings(self):
        for c in ('canon','characters','scenes','conflicts','visual','sources','patches'):
            self.assertEqual(category_for(f'contexts/BOOK-VACUA/{c}/x.md'),c)
        self.assertEqual(category_for('canon/BRAIN.md'),'canon');self.assertEqual(category_for('projects/BOOK-VACUA/WORKING-BIBLE.md'),'working_bible')
    def test_nonmutation(self):
        before=copy.deepcopy(self.p);find_context(self.p,'ordinary');self.assertEqual(before,self.p)

if __name__=='__main__': unittest.main()
