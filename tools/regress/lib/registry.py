"""How tests are declared, and what the spec says about them.

    PART = 1
    FILES = ['tools/headless/parties/ng_x.txt']          # every test of this file may read these

    @test('NG-05', 'Story flags', 'P0', 'R/q')
    def story_flags(t, case):
        g = t.game('overworld:vanilla+')
        t.equal(g.r8('*gSaveBlock1Ptr+0x137C') & 0x17, 0x17, 'flags at 0x137C')

Cases: cases=['a', 'b'] or [('a', parameter), ...]; CASE is the parameter (the name if there is none), None for a test without cases.
"""
import ast
import glob
import importlib.util
import os
import re
import sys

import env

TESTS, BATCHES = {}, {}


class Test:
    def __init__(self, id, name, priority, tier, function, part, module, cases, bug, needs, files, timeout, alone, batch, runs=(), nocache=False):
        self.id, self.name, self.priority, self.function, self.part, self.module = id, name, priority, function, part, module
        self.build, self.tier = tier.split('/')
        self.cases = [(c, c) if isinstance(c, str) else c for c in cases] if cases else [('', None)]
        self.bug, self.needs, self.files, self.timeout, self.alone, self.batch, self.runs, self.nocache = bug, needs, files, timeout, alone, batch, runs, nocache
        self.roms = {'S': ['R'], 'R': ['R'], 'T': ['T'], 'R+T': ['R', 'T'], 'O': ['R']}[self.build]


def test(id, name, priority, tier, cases=None, xfail=None, needs=(), files=(), timeout=900, alone=False, roms=None, runs=(), nocache=False):
    """XFAIL: the bug's ID, for section 9; the test must then make one t.known_bug check. NEEDS: optional inputs ('v1.48' ROM, 'v1.46' ROM, 'fixture:v1.46-rel').
    FILES: repo paths or globs the test reads. ALONE: runs after the pool, by itself.
    RUNS: IDs or prefixes of other tests that this one runs: what they read decides its result too.
    NOCACHE: checks this very run, so its result is never kept."""
    def declare(function):
        frame = function.__globals__
        if id in TESTS:
            raise ValueError(f'{id} is declared twice')
        made = Test(id, name, priority, tier, function, frame['PART'], frame['__file__'], cases, xfail, tuple(needs),
                    tuple(frame.get('FILES', ())) + tuple(files), timeout, alone, None, tuple(runs), nocache)
        if roms:
            made.roms = list(roms)
        TESTS[id] = made
        return function
    return declare


def batch(name, tests, function, part, module, files=(), roms=('R',)):
    """Tests that run in one process: FUNCTION(ids, folder) -> {id: (status, message, seconds)}. TESTS: {id: (name, priority)}."""
    BATCHES[name] = function
    for id, (title, priority) in tests.items():
        TESTS[id] = Test(id, title, priority, 'R/q', None, part, module, None, None, (), tuple(files), 0, False, name)
        TESTS[id].roms = list(roms)


def load():
    """Imports every tests/test_*.py (and the drivers they use)."""
    if TESTS:
        return TESTS
    for folder in (env.SUITE, env.SUITE + '/tests'):
        if folder not in sys.path:
            sys.path.insert(1, folder)
    for path in sorted(glob.glob(env.SUITE + '/tests/test_*.py')):
        name = os.path.basename(path)[:-3]
        if name in sys.modules:  # another test file imported it
            continue
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return TESTS


def imported(path, seen=None):
    """The suite's own modules a file imports (drivers/, tests/), and theirs."""
    seen = set() if seen is None else seen
    for node in ast.walk(ast.parse(open(path).read())):
        names = []
        if isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module] + [f'{node.module}.{a.name}' for a in node.names]
        elif isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        for name in names:
            for folder in (env.SUITE, env.SUITE + '/tests'):
                found = os.path.join(folder, name.replace('.', '/') + '.py')
                if os.path.exists(found) and found not in seen:
                    seen.add(found)
                    imported(found, seen)
    return seen


def built_parts():
    """The parts whose progress file says they are built."""
    out = set()
    for path in glob.glob(env.SUITE + '/progress/part*.md'):
        first = open(path).readline()
        if re.search(r'\bbuilt: yes\b', first):
            out.add(int(re.search(r'part(\d+)', path)[1]))
    return out


PREFIX_PARTS = {'HAR': 0, 'TTL': 1, 'NG': 1, 'PRE': 1, 'STY': 1, 'MNU': 1, 'OPT': 2, 'TXT': 2, 'TUT': 2, 'BOX': 3, 'EDT': 3, 'INF': 4,
                'CALC': 4, 'PRV': 4, 'SPD': 0, 'SPX': 5, 'TWR': 6, 'DOM': 6, 'PAL': 6, 'ARE': 6, 'FAC': 7, 'PIK': 7, 'PYR': 7, 'KS': 8,
                'BRN': 8, 'XFC': 8, 'SAV': 9, 'PKD': 10, 'CAN': 11}
XF_PARTS = {'XF-01': 3, 'XF-02': 3, 'XF-03': 1, 'XF-04': 4, 'XF-05': 1, 'XF-06': 7, 'XF-07': 3, 'XF-08': 4, 'XF-09': 5}


def part_of(id):
    return XF_PARTS[id] if id.startswith('XF-') else PREFIX_PARTS[id.split('-')[0]]


def spec_rows(path=None):
    """{id: (name, priority, tier, cases)} from the tables of sections 8 and 9."""
    text = open(path or env.src(env.SPEC), encoding='utf-8').read()
    text = text[text.index('\n## 8. Tests'):text.index('\n## 10. Coverage matrix')]
    rows, columns = {}, {}
    for line in text.splitlines():
        if not line.startswith('|'):
            columns = {}
            continue
        cells = [c.strip() for c in re.split(r'(?<!\\)\|', line)[1:-1]]
        if cells[0] == 'ID':
            columns = {}
            for i, c in enumerate(cells):
                columns.setdefault(c, i)
            twice = cells.count('ID') == 2
            continue
        if not columns or not re.fullmatch(r'[A-Z]+-\d+', cells[0]):
            continue
        if twice:  # the SPD table: two tests to a row
            for i in (0, 3):
                rows[cells[i]] = cells[i + 1].strip('`'), cells[i + 2], 'R/q', 1
        else:
            rows[cells[0]] = cells[columns['Name']], cells[columns['Pri']], cells[columns['Tier']], int(cells[columns['Cases']] or 1)
    return rows
