"""Body word count of docs/writeup.md: headings, tables, italic captions, the figure line and HTML comments are not counted."""
import re, sys
p = sys.argv[1] if len(sys.argv) > 1 else 'docs/writeup.md'; s = open(p).read()
n = 0; per = {}; sec = 'head'
for line in s.split('\n'):
    t = line.strip()
    if not t: continue
    if t.startswith('## '): sec = t[3:6]; continue
    if t.startswith('#') or t.startswith('|') or re.match(r'\*[^*]', t) or t.startswith('![') or t.startswith('<!--'): continue
    w = len(re.findall(r'\S+', t)); n += w; per[sec] = per.get(sec, 0) + w
s = re.sub(r'<!-- word count: .* -->', f'<!-- word count: {n} (body text; headings, tables, captions and the figure are not counted) -->', s)
open(p, 'w').write(s); print('body words:', n, per)
