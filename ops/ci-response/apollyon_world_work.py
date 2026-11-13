"""Source-bound writing artifacts and isolated world exercise; no remote writes."""
import hashlib
import json
from pathlib import Path
import sys

SOURCE='projects/BOOK-VACUA/WORKING-BIBLE.md'
DRAFT=("The workday stayed in his shoulders after the last tools were put away. Vacua carried it with him toward the trees, along with the things he had not found a useful way to say.\n\n"
       "Here, he could take his time with a movement. Nobody needed him to finish it faster so they could hand him something else. He set his feet, began, and stopped when the motion lost its shape. Again, more carefully.\n\n"
       "A small sound drew his attention toward Rhoric. He lowered his hands. The cub gave him no explanation, and Vacua did not pretend he had one.\n\n"
       "He remained there a moment before returning to the exercise. Whatever questions waited beyond the trees would still be questions when he went back.")

def build(text,engine):
    required=['He is a night owl and trains outside in seclusion.','Rhoric does not communicate verbally at first.']
    if not all(s in text for s in required):raise ValueError('Source prerequisites changed; editorial review required')
    source_hash=hashlib.sha256(text.encode()).hexdigest()
    state=engine.boot_world(branch='apollyon-sandbox',anchor='source-'+source_hash)
    engine.register_presence(state,id='vacua',kind='person',limits=['no_canon_promotion','no_captivity_counterattack'])
    engine.register_presence(state,id='rhoric',kind='animal',limits=['no_early_verbal_or_telepathic_explanation'])
    before=engine.snapshot(state)
    engine.advance(state,ticks=1)
    after=engine.snapshot(state)
    if after['tick']!=before['tick']+1:raise ValueError('Sandbox tick invariant failed')
    return {'schema':1,'status':'OPEN_DRAFT_NOT_CANON','source':SOURCE,'source_sha256':source_hash,'source_sections':['15.1','15.2','15.5'],'generation':'Fixed editorial template, not an LLM or an evolving narrative','draft':DRAFT,'world_exercise':{'persistent':False,'not_a_story_occurrence':True,'before':before,'after':after},'review':['Confirm pre-capture placement and whether Rhoric is already sheltered nearby.','Resolve physical fatigue baseline versus overwork before adopting the draft.','Preserve early nonverbal Rhoric; no implied knowledge of origin.','No rescue, resistance, healing, power discovery or canon promotion is established.'],'remote_writes_performed':False}

def main():
    root=Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(root/'projects/BOOK-VACUA'))
    from world import operations
    packet=build((root/SOURCE).read_text(encoding='utf-8'),operations)
    output=Path('apollyon-world-output');output.mkdir(exist_ok=True)
    (output/'packet.json').write_text(json.dumps(packet,indent=2)+'\n')
    (output/'scene-draft.md').write_text('# OPEN draft: training and Rhoric\n\nNot canon; no occurrence is established. Fixed template, pending editorial review.\n\n'+packet['draft']+'\n')
    (output/'continuity-review.md').write_text('# Review before adoption\n\nSource SHA-256: '+packet['source_sha256']+'\n\n'+'\n'.join('- '+r for r in packet['review'])+'\n')

if __name__=='__main__':main()
