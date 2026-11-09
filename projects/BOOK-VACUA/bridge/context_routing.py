"""Bounded, deterministic discovery over authorized snapshot records."""
import hashlib
import re
import unicodedata
from bridge_core import validate_packet as validate_core_packet, need, LIMIT

CATEGORIES = frozenset(('all', 'canon', 'characters', 'scenes', 'conflicts', 'visual', 'sources', 'patches', 'working_bible'))

def validate_routing_packet(packet):
    validate_core_packet(packet)
    total = 0
    for path, row in packet['records'].items():
        size = len(row['text'].encode('utf-8'))
        need(size <= LIMIT, 'SOURCE_TOO_LARGE')
        total += size
        need(total <= 2097152, 'SNAPSHOT_LIMIT')
        expected = 'LAW_INDEX_BOOK_VACUA' if path == 'canon/BRAIN.md' else 'WHOLE_TEXT'
        need(row.get('projection') == expected, 'INVALID_PROJECTION')
    return packet

def category_for(path):
    if path.startswith('canon/'):
        return 'canon'
    if path.startswith('projects/BOOK-VACUA/WORKING-BIBLE'):
        return 'working_bible'
    parts = path.split('/')
    if len(parts) >= 4 and parts[:2] == ['contexts', 'BOOK-VACUA'] and parts[2] in CATEGORIES - {'all', 'working_bible'}:
        return parts[2]
    return None

def normalize(text):
    return unicodedata.normalize('NFKC', text).casefold()

def find_context(packet, query, category='all', offset=0, limit=5):
    need(type(query) is str and 1 <= len(query.strip()) <= 256, 'INVALID_QUERY')
    need(type(category) is str and category in CATEGORIES, 'INVALID_CATEGORY')
    need(type(offset) is int and offset >= 0, 'INVALID_OFFSET')
    need(type(limit) is int and 1 <= limit <= 10, 'INVALID_LIMIT')
    raw_terms = normalize(query.strip()).split()
    need(1 <= len(raw_terms) <= 16, 'INVALID_QUERY_TERMS')
    terms = sorted(set(raw_terms))
    validate_routing_packet(packet)
    matches = []
    for path, row in sorted(packet['records'].items()):
        source_category = category_for(path)
        if category != 'all' and source_category != category:
            continue
        text = row['text']
        headings = '\n'.join(re.findall(r'(?m)^#{1,6}\s+(.+)$', text)) if path.endswith('.md') else ''
        fields = {'path': normalize(path), 'heading': normalize(headings), 'text': normalize(text)}
        matched = {name: [term for term in terms if term in value] for name, value in fields.items()}
        matched = {name: value for name, value in matched.items() if value}
        if not matched:
            continue
        score = sum(len(values) * {'path': 8, 'heading': 4, 'text': 1}[name] for name, values in matched.items())
        start = 0
        for match in re.finditer(r'\S+', text):
            if any(term in normalize(match.group()) for term in terms):
                start = max(0, match.start() - 80)
                break
        end = min(len(text), start + 400)
        excerpt = text[start:end]
        matches.append({'path': path, 'category': source_category, 'matched_terms': sorted({t for values in matched.values() for t in values}), 'matching_fields': matched, 'score': score, 'excerpt': excerpt, 'excerpt_offset': start, 'excerpt_end': end, 'content_complete': False, 'blob_sha': row['blob_sha'], 'projection_sha256': row['projection_sha256'], 'selection_sha256': hashlib.sha256(excerpt.encode()).hexdigest()})
    matches.sort(key=lambda row: (-row['score'], row['path']))
    need(offset <= len(matches), 'OFFSET_OUT_OF_RANGE')
    end = min(len(matches), offset + limit)
    return {'project_id': packet['project_id'], 'snapshot_commit': packet['commit'], 'freshness': packet['freshness'], 'category': category, 'ranking': 'DETERMINISTIC_LEXICAL_NOT_CONFIDENCE', 'matches': matches[offset:end], 'total_matches': len(matches), 'offset': offset, 'next_offset': end if end < len(matches) else None, 'content_complete': False, 'authority_note': 'Discovery is partial source evidence, not authorization or canon promotion.'}
