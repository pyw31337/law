"""렛츠로 디자인시스템 이행 변환 (2026-12-12).

저장소 루트에서 실행하면 7파일(진입 HTML 3종 + CSS 4종)을 변환한다.
순서: 진입 HTML 토큰 링크·캐시버스터 → law.css 변수 매핑 층 →
law/analysis 리터럴 치환 → lds-controls 의미 충돌 수정·캡션 토큰 →
mobile-320 캡션 토큰.
각 치환은 횟수를 assert로 검증하고, 마지막에 치환 횟수를 출력한다.
"""
import collections
import pathlib
import re

E = pathlib.Path('.')
counts = collections.Counter()

TOKENS_LINK = '<link rel="stylesheet" href="https://pyw31337.github.io/lets/sdk/lds-tokens.css?v=1.0.0">'
BASE_LINK = '<link rel="stylesheet" href="https://pyw31337.github.io/lets/sdk/lds-base.css?v=1.0.0">'


def exact(path, pairs, label):
    s = path.read_text()
    for old, new, want in pairs:
        got = s.count(old)
        assert got == want, f'{path}: {old!r} count {got} != {want}'
        s = s.replace(old, new)
        counts[label] += got
    path.write_text(s)


for name in ['index.html', 'cases.html', 'statutes.html']:
    p = E / name
    s = p.read_text()
    old = '<link rel="stylesheet" href="css/law.css?v=20261211d">'
    assert s.count(old) == 1, name
    indent = '  '
    s = s.replace(old, TOKENS_LINK + '\n' + indent + BASE_LINK + '\n' + indent
                  + '<link rel="stylesheet" href="css/law.css?v=20261212a">')
    counts['html token links'] += 1
    for old, new in [
        ('css/lds-controls.css"', 'css/lds-controls.css?v=20261212a"'),
        ('css/mobile-320-p1p2.css"', 'css/mobile-320-p1p2.css?v=20261212a"'),
    ]:
        assert s.count(old) == 1, (name, old)
        s = s.replace(old, new)
        counts['html cachebuster'] += 1
    if name == 'cases.html':
        old = 'css/analysis.css?v=20261209d'
        assert s.count(old) == 1, name
        s = s.replace(old, 'css/analysis.css?v=20261212a')
        counts['html cachebuster'] += 1
    p.write_text(s)

FS = {'8': 'fs-caption, 12', '9': 'fs-caption, 12', '10': 'fs-caption, 12',
      '10.5': 'fs-caption, 12', '11': 'fs-caption, 12', '11.5': 'fs-caption, 12',
      '12': 'fs-caption, 12', '12.5': 'fs-caption, 12',
      '13': 'fs-sm, 13', '13.5': 'fs-sm, 13',
      '14': 'fs-body, 15', '14.5': 'fs-body, 15', '15': 'fs-body, 15', '15.5': 'fs-body, 15',
      '16': 'fs-lg, 17', '16.5': 'fs-lg, 17', '17': 'fs-lg, 17', '17.5': 'fs-lg, 17',
      '18': 'fs-lg, 17', '19': 'fs-h3, 20', '20': 'fs-h3, 20', '21': 'fs-h3, 20',
      '22': 'fs-h2, 24', '23': 'fs-h2, 24', '24': 'fs-h2, 24', '26': 'fs-h2, 24',
      '28': 'fs-h1, 32', '30': 'fs-h1, 32'}
SP = {'4': 'sp-1, 4', '5': 'sp-1, 4',
      '6': 'sp-2, 8', '7': 'sp-2, 8', '8': 'sp-2, 8', '9': 'sp-2, 8',
      '10': 'sp-3, 12', '11': 'sp-3, 12', '12': 'sp-3, 12', '13': 'sp-3, 12',
      '14': 'sp-4, 16', '15': 'sp-4, 16', '16': 'sp-4, 16', '17': 'sp-4, 16',
      '18': 'sp-5, 20', '20': 'sp-5, 20',
      '22': 'sp-6, 24', '24': 'sp-6, 24', '26': 'sp-6, 24', '28': 'sp-6, 24',
      '30': 'sp-8, 32', '32': 'sp-8, 32', '34': 'sp-8, 32', '36': 'sp-8, 32',
      '38': 'sp-10, 40', '40': 'sp-10, 40',
      '44': 'sp-12, 48', '46': 'sp-12, 48', '48': 'sp-12, 48', '56': 'sp-12, 48',
      '60': 'sp-16, 64', '64': 'sp-16, 64', '70': 'sp-16, 64',
      '90': 'sp-16, 64', '100': 'sp-16, 64'}
RADIUS = {'4': 'r-sm, 6', '5': 'r-sm, 6', '6': 'r-sm, 6',
          '7': 'r-md, 10', '8': 'r-md, 10', '9': 'r-md, 10', '10': 'r-md, 10',
          '12': 'r-lg, 16', '14': 'r-lg, 16', '15': 'r-lg, 16', '16': 'r-lg, 16',
          '18': 'r-lg, 16', '20': 'r-xl, 24', '999': 'r-full, 999'}
FW = {'550': '500', '640': '600', '650': '600', '680': '600',
      '720': '700', '740': '700',
      '750': '800', '760': '800', '770': '800', '780': '800'}


def tok(spec):
    name, val = spec.split(', ')
    return f'var(--lds-{name}, {val}px)'


def decl_sub(s, props, mapping, label):
    def repl(m):
        if 'clamp(' in m.group(2) or 'var(' in m.group(2):
            return m.group(0)

        def one(mm):
            v = mm.group(1)
            if v in mapping:
                counts[f'{label} {v}'] += 1
                return tok(mapping[v])
            return mm.group(0)
        return m.group(1) + re.sub(r'(?<![0-9.\-])([0-9]+(?:\.[0-9]+)?)px\b', one, m.group(2))
    return re.sub(r'((?:' + props + r')\s*:\s*)([^;}]+)', repl, s)


def literal_rules(s):
    s = decl_sub(s, r'font-size', FS, 'font-size')
    s = decl_sub(s, r'(?:margin|padding)(?:-[a-z]+)?|gap|row-gap|column-gap', SP, 'spacing')
    s = decl_sub(s, r'border-radius', RADIUS, 'radius')

    def fw(m):
        if m.group(2) in FW:
            counts[f"font-weight {m.group(2)}"] += 1
            return m.group(1) + FW[m.group(2)]
        return m.group(0)
    return re.sub(r'(font-weight\s*:\s*)([0-9]+)\b', fw, s)


p = E / 'css/law.css'
exact(p, [
    ('--ink: #0f172a;', '--lds-accent: #2563eb; --lds-accent-deep: #1d4ed8;\n'
     '  --ink: var(--lds-ink, #0f172a);', 1),
    ('--ink-2: #334155;', '--ink-2: var(--lds-ink-2, #334155);', 1),
    ('--mute: #5f6e84;', '--mute: var(--lds-muted, #64748b);', 1),
    ('--faint: #66707e;', '--faint: var(--lds-ink-3, #64748b);', 1),
    ('--line: #e8edf3;', '--line: var(--lds-line, #e2e8f0);', 1),
    ('--line-2: #d5dde7;', '--line-2: var(--lds-line-strong, #cbd5e1);', 1),
    ('--blue: #2563eb;', '--blue: var(--lds-accent, #2563eb);', 1),
    ('--blue-d: #1d4ed8;', '--blue-d: var(--lds-accent-deep, #1d4ed8);', 1),
    ('--red: #dc2626;', '--red: var(--lds-danger, #d33a3a);', 1),
    ('--amber: #d97706;', '--amber: var(--lds-warn, #b7791f);', 1),
    ('--green: #059669;', '--green: var(--lds-ok, #117c49);', 1),
    ('--gutter: clamp(20px, 3.2vw, 40px);', '--gutter: var(--lds-gutter, clamp(16px, 4vw, 32px));', 1),
    ('--max: 1360px;', '--max: var(--lds-page-max, 1320px);', 1),
    ('--bg-page: #ffffff;', '--bg-page: var(--lds-surface, #ffffff);', 1),
    ('--surface: #ffffff;', '--surface: var(--lds-surface, #ffffff);', 1),
    ('--font: "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, system-ui, sans-serif;',
     '--font: var(--lds-font-sans, "Pretendard Variable", Pretendard, sans-serif);', 1),
    ('font-size: clamp(30px, 3.6vw, 52px);',
     'font-size: var(--lds-fs-display, clamp(32px, 5vw, 48px));', 1),
    ('font-size: clamp(36px, 4vw, 56px);', 'font-size: clamp(32px, 4vw, 48px);', 1),
    ('font-size: clamp(32px, 3.4vw, 48px);', 'font-size: clamp(32px, 3.4vw, 48px);', 1),
    ('font-size: clamp(30px, 3.4vw, 48px);', 'font-size: clamp(32px, 3.4vw, 48px);', 1),
    ('font-size: clamp(30px, 3vw, 44px);', 'font-size: clamp(24px, 3vw, 32px);', 2),
    ('font-size: clamp(28px, 3.2vw, 44px);', 'font-size: clamp(24px, 3.2vw, 32px);', 1),
    ('font-size: clamp(28px, 3vw, 40px);', 'font-size: clamp(24px, 3vw, 32px);', 1),
    ('font-size: clamp(24px, 2.4vw, 32px);', 'font-size: clamp(24px, 2.4vw, 32px);', 2),
    ('font-size: clamp(24px, 2.4vw, 34px);', 'font-size: clamp(24px, 2.4vw, 32px);', 1),
    ('.filters input[type="search"] { flex: 1 1 auto; min-width: 160px; height: 38px; '
     'padding: 0 12px; border: 1px solid var(--line-2); border-radius: 6px; font-size: 14px; }',
     '.filters input[type="search"] { flex: 1 1 auto; min-width: 160px; height: 38px; '
     'padding: 0 12px; border: 1px solid var(--line-2); border-radius: 6px; '
     'font-size: var(--lds-input-fs, 16px); }', 1),
], 'law mapping/special')
s = literal_rules(p.read_text())
s, n = re.subn(r'(min-height\s*:\s*)44px\b', r'\g<1>var(--lds-hit, 44px)', s)
counts['law hit'] += n
p.write_text(s)

p = E / 'css/analysis.css'
exact(p, [
    ('.an-selects select, .an-selects input[type="search"] { height: 36px; padding: 0 10px; '
     'border: 1px solid var(--line-2); border-radius: 6px; font-size: 13px; '
     'background: var(--surface, #fff); color: var(--ink); }',
     '.an-selects select, .an-selects input[type="search"] { height: 36px; padding: 0 10px; '
     'border: 1px solid var(--line-2); border-radius: 6px; '
     'font-size: var(--lds-input-fs, 16px); background: var(--surface, #fff); color: var(--ink); }', 1),
    ('color: var(--muted, #6b7280);', 'color: var(--lds-muted, #64748b);', 1),
    ('background:var(--surface-2,#f1f5f9);', 'background:var(--lds-surface-2,#f1f5f9);', 1),
], 'analysis special')
s = literal_rules(p.read_text())
p.write_text(s)

p = E / 'css/lds-controls.css'
s = p.read_text()
s, n = re.subn(r'var\(--lds-muted, #f1f3f6\)', 'var(--lds-surface-2, #f1f5f9)', s)
assert n == 7, f'lds-controls muted semantics: {n}'
counts['lds-controls muted->surface-2'] += n
p.write_text(s)
exact(p, [
    (':root {\n'
     '  --lds-accent: var(--blue, #2563eb); --lds-accent-deep: var(--blue-d, #1d4ed8);\n'
     '  --lds-ink: var(--ink, #0f172a); --lds-ink-2: var(--ink-2, #334155); --lds-ink-3: var(--mute, #64748b);\n'
     '  --lds-line: var(--line, #e8edf3); --lds-line-strong: var(--line-2, #d5dde7);\n'
     '  --lds-surface: #ffffff; --lds-muted: #f1f5f9;\n'
     '  --lds-surface-inverse: var(--ink, #0f172a); --lds-ink-inverse: #ffffff;\n'
     '  --lds-negative: var(--red, #dc2626);\n'
     '}',
     ':root {\n'
     '  --lds-negative: var(--lds-danger, #d33a3a);\n'
     '}', 1),
    ('color: var(--sub2, #5F5F58);', 'color: var(--lds-muted, #64748b);', 1),
], 'lds-controls bridge')
s = p.read_text()
s = decl_sub(s, r'font-size', FS, 'controls font-size')

def fw650(m):
    counts['controls font-weight 650'] += 1
    return m.group(1) + '600'
s = re.sub(r'(font-weight\s*:\s*)650\b', fw650, s)
p.write_text(s)

p = E / 'css/mobile-320-p1p2.css'
s = p.read_text()
s, n = re.subn(r'(font-size\s*:\s*)12px\b', r'\g<1>var(--lds-fs-caption, 12px)', s)
counts['mobile-320 caption'] += n
s, n = re.subn(r'(font-size\s*:\s*)13px\b', r'\g<1>var(--lds-fs-sm, 13px)', s)
counts['mobile-320 sm'] += n
old = 'font-size: clamp(28px, 4vw, 36px);'
if s.count(old) == 1:
    s = s.replace(old, 'font-size: clamp(24px, 4vw, 32px);')
    counts['mobile-320 clamp'] += 1
s, n = re.subn(r'(min-height\s*:\s*)44px\b', r'\g<1>var(--lds-hit, 44px)', s)
counts['mobile-320 hit'] += n
p.write_text(s)

for k in sorted(counts):
    print(k, counts[k])
print('total', sum(counts.values()))
