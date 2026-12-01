import json
import re
import sys
import time
from html.parser import HTMLParser
from html import escape
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
GFG = 'ranjan22054204'
TUF = 'ranjan_22054204'
PALETTE = {'School / Basic':'#93a8bc','Basic':'#2ec4a6','Core':'#ffb454','Pro':'#f07178','Easy':'#2ec4a6','Medium':'#ffb454','Hard':'#f07178','Other':'#93a8bc'}

def fetch(url):
    req = Request(url, headers={'User-Agent':'Mozilla/5.0','Accept':'application/json,text/html;q=0.9'})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=30) as response:
                return response.read().decode('utf-8')
        except HTTPError as exc:
            if exc.code in (400, 401, 403, 404) or attempt == 2:
                raise
            retry_after = exc.headers.get('Retry-After') if exc.headers else None
            delay = min(15, int(retry_after)) if retry_after and retry_after.isdigit() else 3 * (2 ** attempt)
            time.sleep(delay)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3 * (2 ** attempt))

def number(n):
    if isinstance(n, bool) or not isinstance(n, (int, str)) or not re.fullmatch(r'\d+', str(n)):
        raise ValueError(f'Invalid count: {n!r}')
    return int(n)

def validate(total, rows):
    total = number(total)
    rows = [(label, number(n)) for label,n in rows]
    if sum(n for _,n in rows) != total:
        raise ValueError('Difficulty counts do not match total')
    return total, rows

def gfg_parse(payload):
    if payload.get('error') or payload.get('status') not in (None,'success'):
        raise ValueError('API returned an error')
    data = payload.get('data', payload)
    total = data.get('totalSolved', data.get('totalProblemsSolved'))
    raw = data.get('byDifficulty',data.get('problemsByDifficulty',data))
    d = {str(k).lower():v for k,v in raw.items()}
    # Require the three principal difficulty fields; no fabricated zero counts.
    rows = [('School / Basic',number(d.get('school',0))+number(d.get('basic',0))),('Easy',d['easy']),('Medium',d['medium']),('Hard',d['hard'])]
    return validate(total,rows)

def get_gfg():
    errors=[]
    for suffix in ('/stats',''):
        try:
            return gfg_parse(json.loads(fetch(f'https://gfg-stats.tashif.codes/{GFG}{suffix}')))
        except Exception as exc:
            errors.append(str(exc))
    raise RuntimeError('; '.join(errors))

class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
        self.hidden=0
    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','noscript'): self.hidden+=1
    def handle_endtag(self, tag):
        if tag in ('script','style','noscript') and self.hidden: self.hidden-=1
    def handle_data(self,data):
        if not self.hidden and data.strip(): self.parts.append(data.strip())

def tuf_html_parse(html):
    p = VisibleText()
    p.feed(html)
    text = ' '.join(p.parts)
    # The profile also contains linked platforms and hidden tabs. Match a
    # complete TUF-specific group, not the first fraction on the page.
    sections = re.findall(r'DSA Progress(.*?)(?=DSA Topic-wise Analysis|At a Glance|$)', text, re.I | re.S)
    summary = re.search(r'At a Glance\s+.*?Problems solved\s*([\d,]+)', text, re.I | re.S)
    expected = int(summary.group(1).replace(',', '')) if summary else None
    frac = r'([\d,]+)\s*/\s*[\d,]+'
    pattern = re.compile(r'\bBasic\s*'+frac+r'\s*Core\s*'+frac+r'\s*Pro\s*'+frac, re.I)
    candidates = []
    for section in sections:
        for match in pattern.finditer(section):
            rows = [(label, int(value.replace(',', ''))) for label, value in zip(('Basic','Core','Pro'), match.groups())]
            total = sum(n for _, n in rows)
            preceding = list(re.finditer(frac, section[:match.start()]))
            reported = int(preceding[-1].group(1).replace(',', '')) if preceding else None
            if expected is not None and total != expected:
                continue
            if expected is None and reported != total:
                continue
            candidates.append((total, rows))
    if not candidates or any(item != candidates[0] for item in candidates):
        raise ValueError(f'No unambiguous TUF difficulty group (profile total={expected})')
    return candidates[0]


def tuf_api_parse(payload):
    if payload.get('status') != 'success':
        raise ValueError('TUF API error')
    d = payload['data']
    raw = {k.lower(): v for k, v in d['byDifficulty'].items()}
    # Some responses contain unused zero-valued fields. Try each complete
    # set and accept only a set whose sum matches the reported total.
    for keys in (('basic','core','pro'), ('easy','medium','hard')):
        if all(k in raw for k in keys):
            try:
                return validate(d['totalSolved'], [(k.capitalize(), raw[k]) for k in keys])
            except ValueError:
                pass
    raise ValueError(f'TUF API total={d.get("totalSolved")}, difficulty={raw}')


def get_tuf():
    try:
        result = tuf_html_parse(fetch(f'https://takeuforward.org/profile/{TUF}'))
        print('TUF source: public profile')
        return result
    except Exception as exc:
        print(f'TUF profile parse failed; trying community API: {exc}')
    result = tuf_api_parse(json.loads(fetch(f'https://tuf-stats.tashif.codes/{TUF}/stats')))
    print('TUF source: community API')
    return result


def render(platform, username, accent, total, rows):
    unknown=total is None
    value='—' if unknown else f'{total:,}'
    row_markup=[]
    for i,(label,n) in enumerate(rows):
        y=119+i*26 if len(rows)==4 else 119+i*35
        h=23 if len(rows)==4 else 29
        v='—' if n is None else f'{n:,}'
        row_markup.append(f'<rect x="16" y="{y}" width="288" height="{h}" rx="5" fill="#151e2a"/><text x="27" y="{y+h/2+4}" font-size="13" font-weight="600" fill="{PALETTE[label]}">{escape(label)}</text><text x="290" y="{y+h/2+5}" text-anchor="end" font-size="16" font-weight="bold" fill="#e6edf3">{v}</text>')
    subtitle='Awaiting first successful sync' if unknown else 'Total solved'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="320" height="236" viewBox="0 0 320 236" role="img" aria-label="{escape(platform)} statistics">
<rect x="1" y="1" width="318" height="234" rx="10" fill="#0d1117" stroke="#303d50" stroke-width="1.5"/>
<g font-family="Arial, Helvetica, sans-serif">
<text x="16" y="27" font-size="18" font-weight="bold" fill="{accent}">{escape(platform)}</text>
<text x="16" y="46" font-size="11" fill="#9ca9bc">{escape(username)}</text>
<line x1="16" x2="304" y1="58" y2="58" stroke="#303d50"/>
<text x="160" y="91" text-anchor="middle" font-size="28" font-weight="bold" fill="#f0f6fc">{value}</text>
<text x="160" y="107" text-anchor="middle" font-size="11" fill="#9ca9bc">{subtitle}</text>
{''.join(row_markup)}
</g></svg>\n'''

PLATFORMS=[('gfg','GeeksforGeeks',GFG,'#52b788',get_gfg),('tuf','takeUforward',TUF,'#fb6467',get_tuf)]

def main():
    failed=[]
    for slug,name,user,accent,getter in PLATFORMS:
        try:
            total,rows=getter()
            path=ROOT/'assets'/f'{slug}.svg'
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(render(name,user,accent,total,rows),encoding='utf-8')
            print(f'{name}: {total} — {rows}')
        except Exception as exc:
            failed.append(name)
            print(f'::warning::{name} update failed; keeping previous card: {exc}')
    return bool(failed)

if __name__=='__main__':
    sys.exit(main())
