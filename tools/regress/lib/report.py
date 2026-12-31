"""summary.txt, results.json and junit.xml (section 3.3)."""
import json
import os
from xml.sax.saxutils import escape, quoteattr

BAD = ('FAIL', 'ERROR', 'XPASS')
ORDER = ('PASS', 'FAIL', 'ERROR', 'SKIP', 'XFAIL', 'XPASS')


def label(r):
    return f'{r["id"]}[{r["case"]}]' if r['case'] else r['id']


def write(folder, run, results, problems, notes):
    """Returns the summary's text. PROBLEMS: run-level errors (each counts as an ERROR). NOTES: its last lines."""
    count = {s: sum(r['status'] == s for r in results) for s in ORDER}
    count['ERROR'] += len(problems)
    cached = sum(bool(r.get('cached')) for r in results)
    lines = [f'REGRESS {run["tier"]}: ' + ' '.join(f'{s} {count[s]}' for s in ORDER) + f' of {len(results)} cases, {run["seconds"]:.0f} s'
             + (f' ({cached} cached)' if cached else '')]
    lines += [f'ERROR run: {p}' for p in problems]
    for status in ('FAIL', 'ERROR', 'XPASS', 'SKIP'):
        lines += [f'{status:5} {label(r)} {r["name"]}: {r["message"]}' for r in results if r['status'] == status]
    expected = [r for r in results if r['status'] == 'XFAIL']
    if expected:
        lines.append('Known bugs, failing as expected:')
        lines += [f'  {r["bug"]} {label(r)} {r["name"]}: {r["message"][:300]}' for r in expected]
    text = '\n'.join(lines + notes) + '\n'
    with open(f'{folder}/summary.txt', 'w') as f:
        f.write(text)
    with open(f'{folder}/results.json', 'w') as f:
        json.dump({'run': {**run, 'problems': problems}, 'tests': results}, f, indent=1)
    with open(f'{folder}/junit.xml', 'w') as f:
        failures = sum(r['status'] in BAD for r in results)
        f.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="regress-{run["tier"]}" tests="{len(results)}" failures="{failures}" '
                f'skipped="{count["SKIP"]}" time="{run["seconds"]:.0f}">\n')
        for r in results:
            inner = ''
            if r['status'] in BAD:
                inner = f'<failure type="{r["status"]}">{escape(r["message"])}</failure>'
            elif r['status'] in ('SKIP', 'XFAIL'):
                inner = f'<skipped message={quoteattr(r["status"] + ": " + r["message"][:500])}/>'
            f.write(f' <testcase classname="part{r["part"]}" name={quoteattr(label(r) + " " + r["name"])} time="{r["seconds"] or 0}">{inner}</testcase>\n')
        f.write('</testsuite>\n')
    return text, any(count[s] for s in BAD)


def artifacts(folder, relative):
    return sorted(os.path.join(relative, f) for f in os.listdir(folder)) if os.path.isdir(folder) else []
