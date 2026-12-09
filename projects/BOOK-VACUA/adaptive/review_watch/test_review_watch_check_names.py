"""Guard the check names that branch protection would require.

BRANCH-PROTECTION.md names two checks. If a job in the CI workflow chain is
renamed, the note goes stale and a future protection rule would match nothing.
These tests derive the real check names from the workflow files.
"""
import re
import unittest
from pathlib import Path

NOTE = Path(__file__).resolve().parent / 'BRANCH-PROTECTION.md'
WORKFLOW = '.github/workflows/book-vacua-storyflow-tests.yml'


def repo_root():
    for base in Path(__file__).resolve().parents:
        if (base / '.github' / 'workflows').is_dir():
            return base
    raise AssertionError('repository root not found')


def job_blocks(path):
    """Return job id -> {name, uses, lane} for the top level of a workflow."""
    jobs, current, in_jobs = {}, None, False
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.rstrip() == 'jobs:':
            in_jobs = True
            continue
        if not in_jobs:
            continue
        if line and not line.startswith(' '):
            break
        match = re.match(r'^  ([A-Za-z0-9_-]+):\s*$', line)
        if match:
            current = {'name': None, 'uses': None, 'lane': None}
            jobs[match.group(1)] = current
            continue
        if current is None:
            continue
        for key, spaces in (('name', 4), ('uses', 4), ('lane', 6)):
            match = re.match(r'^ {%d}%s:\s*(.+)$' % (spaces, key), line)
            if match:
                current[key] = match.group(1).strip().strip('\'"')
    return jobs


def check_names(root, workflow, chain=(), lane=None, seen=()):
    """Collect the check names that the workflow chain produces.

    A reusable workflow call adds one name segment per job in the chain. A
    normal job ends the chain. Template names that need runtime data other
    than the lane input are skipped.
    """
    path = root / workflow
    if workflow in seen:
        return set()
    names = set()
    for job_id, job in job_blocks(path).items():
        display = (job['name'] or job_id).replace('${{ inputs.lane }}', lane or '')
        parts = chain + (display,)
        if job['uses']:
            reused = re.sub(r'^\./', '', job['uses'])
            if not reused.startswith('.github/workflows/'):
                continue
            names |= check_names(root, reused, parts, job['lane'] or lane,
                                 seen + (workflow,))
        elif '${{' not in display:
            names.add(' / '.join(parts))
    return names


def note_checks():
    names, inside = [], False
    for line in NOTE.read_text(encoding='utf-8').splitlines():
        if line.startswith('## '):
            inside = line.strip() == '## The two checks'
            continue
        if inside and line.startswith('- '):
            names.extend(re.findall(r'`([^`]+)`', line))
    return names


class CheckNameTests(unittest.TestCase):
    def setUp(self):
        self.derived = check_names(repo_root(), WORKFLOW)
        self.noted = note_checks()

    def test_note_names_two_checks(self):
        self.assertEqual(2, len(self.noted), self.noted)

    def test_note_checks_match_the_workflow_jobs(self):
        missing = [name for name in self.noted if name not in self.derived]
        self.assertEqual([], missing,
                         'BRANCH-PROTECTION.md names checks that the workflows '
                         'no longer produce: %s. Update the note or the job '
                         'names. Derived names: %s' % (missing, sorted(self.derived)))


if __name__ == '__main__':
    unittest.main()
