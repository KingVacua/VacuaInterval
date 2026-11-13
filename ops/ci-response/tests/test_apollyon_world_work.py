import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('work',Path(__file__).resolve().parents[1]/'apollyon_world_work.py')
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
TEXT='He is a night owl and trains outside in seclusion. Rhoric does not communicate verbally at first.'
class Engine:
    def boot_world(self,**kw):return {'tick':0,'presences':{},**kw}
    def register_presence(self,s,**kw):s['presences'][kw['id']]=kw
    def snapshot(self,s):return {**s,'presences':dict(s['presences'])}
    def advance(self,s,ticks):s['tick']+=ticks
class Tests(unittest.TestCase):
    def test_open_only(self):self.assertEqual(w.build(TEXT,Engine())['status'],'OPEN_DRAFT_NOT_CANON')
    def test_no_remote_writes(self):self.assertFalse(w.build(TEXT,Engine())['remote_writes_performed'])
    def test_source_change_blocks(self):
        with self.assertRaises(ValueError):w.build('changed',Engine())
    def test_isolated_tick(self):
        p=w.build(TEXT,Engine());self.assertEqual(p['world_exercise']['after']['tick'],1);self.assertFalse(p['world_exercise']['persistent'])
    def test_repeat_deterministic(self):self.assertEqual(w.build(TEXT,Engine()),w.build(TEXT,Engine()))
    def test_no_canon_occurrence(self):self.assertTrue(w.build(TEXT,Engine())['world_exercise']['not_a_story_occurrence'])
