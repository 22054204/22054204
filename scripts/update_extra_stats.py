from dataclasses import dataclass
from datetime import datetime, timezone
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
GFG_OFFICIAL_URL = 'https://practiceapi.geeksforgeeks.org/api/v1/user/problems/submissions/'
GFG_FALLBACK_URL = f'https://gfg-stats.tashif.codes/{GFG}/stats'
PALETTE = {
    'School / Basic': '#93a8bc',
    'Basic': '#2ec4a6',
    'Core': '#ffb454',
    'Pro': '#f07178',
    'Easy': '#2ec4a6',
    'Medium': '#ffb454',
    'Hard': '#f07178',
    'Other': '#93a8bc',
}
GFG_DIFFICULTIES = ('school', 'basic', 'easy', 'medium', 'hard')


@dataclass(frozen=True)
class StatsResult:
    total: int
    rows: list[tuple[str, int]]
    source: str
    authoritative: bool
    fetched_at: str
    cache_info: str = ''
    is_cached: bool = False


def utc_now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def fetch_response(url, *, method='GET', data=None, headers=None, timeout=25):
    req_headers = {
        'User-Agent': 'Mozilla/5.0',
        'Accept': 'application/json,text/html;q=0.9',
        'Cache-Control': 'no-cache',
        'Pragma': 'no-cache',
    }
    if headers:
        req_headers.update(headers)
    req = Request(url, data=data, headers=req_headers, method=method)
    for attempt in range(3):
        try:
            with urlopen(req, timeout=timeout) as response:
                body = response.read().decode('utf-8')
                resp_headers = {k.lower(): v for k, v in response.headers.items()}
                return body, resp_headers
        except HTTPError as exc:
            if exc.code in (400, 401, 403, 404) or attempt == 2:
                raise
            retry_after = exc.headers.get('Retry-After') if exc.headers else None
            delay = min(20, int(retry_after)) if retry_after and retry_after.isdigit() else 3 * (2 ** attempt)
            time.sleep(delay)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3 * (2 ** attempt))


def fetch(url):
    body, _ = fetch_response(url)
    return body


def number(n):
    if isinstance(n, bool) or not isinstance(n, (int, str)) or not re.fullmatch(r'\d+', str(n)):
        raise ValueError(f'Invalid count: {n!r}')
    return int(n)


def validate(total, rows):
    total = number(total)
    rows = [(label, number(n)) for label, n in rows]
    if sum(n for _, n in rows) != total:
        raise ValueError('Difficulty counts do not match total')
    return total, rows


def gfg_official_parse(payload):
    if not isinstance(payload, dict) or payload.get('status') != 'success':
        raise ValueError('Official GFG API returned an unsuccessful status')
    if 'count' not in payload or 'result' not in payload:
        raise ValueError('Official GFG API response missing count or result')
    result = payload['result']
    if not isinstance(result, dict):
        raise ValueError('Official GFG API result must be an object')

    counts_by_cat = {}
    for key, problems in result.items():
        norm = str(key).lower()
        if norm not in GFG_DIFFICULTIES:
            raise ValueError(f'Unexpected GFG difficulty category: {key!r}')
        if not isinstance(problems, dict):
            raise ValueError(f'Invalid GFG problem collection for {key!r}')
        counts_by_cat[norm] = len(problems)

    rows = [
        ('School / Basic', counts_by_cat.get('school', 0) + counts_by_cat.get('basic', 0)),
        ('Easy', counts_by_cat.get('easy', 0)),
        ('Medium', counts_by_cat.get('medium', 0)),
        ('Hard', counts_by_cat.get('hard', 0)),
    ]
    return validate(payload['count'], rows)


def gfg_parse(payload):
    if not isinstance(payload, dict) or payload.get('error') or payload.get('status') not in (None, 'success'):
        raise ValueError('API returned an error')
    data = payload.get('data', payload)
    if not isinstance(data, dict):
        raise ValueError('GFG API data must be an object')
    total = data.get('totalSolved', data.get('totalProblemsSolved'))
    raw = data.get('byDifficulty', data.get('problemsByDifficulty'))
    if not isinstance(raw, dict):
        raise ValueError('GFG API missing difficulty breakdown')
    d = {str(k).lower(): v for k, v in raw.items()}
    missing = [k for k in GFG_DIFFICULTIES if k not in d]
    if missing:
        raise ValueError(f'GFG API missing difficulty fields: {missing}')
    rows = [
        ('School / Basic', number(d['school']) + number(d['basic'])),
        ('Easy', d['easy']),
        ('Medium', d['medium']),
        ('Hard', d['hard']),
    ]
    return validate(total, rows)


def _describe_cache(headers):
    x_cache = headers.get('x-cache', '')
    age = headers.get('age', '')
    cache_control = headers.get('cache-control', '')
    is_cached = ('hit' in x_cache.lower()) or (age.isdigit() and int(age) > 0)
    parts = [p for p in (f'x-cache={x_cache}' if x_cache else '', f'age={age}' if age else '', f'cache-control={cache_control}' if cache_control else '') if p]
    return ', '.join(parts) or 'none', is_cached


def get_gfg():
    errors = []
    official_body_req = json.dumps({
        'handle': GFG,
        'requestType': '',
        'year': '',
        'month': '',
    }).encode('utf-8')
    official_headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'Origin': 'https://www.geeksforgeeks.org',
        'Referer': 'https://www.geeksforgeeks.org/',
    }
    try:
        body, headers = fetch_response(
            GFG_OFFICIAL_URL,
            method='POST',
            data=official_body_req,
            headers=official_headers,
        )
        total, rows = gfg_official_parse(json.loads(body))
        cache_info, is_cached = _describe_cache(headers)
        fetched_at = utc_now_iso()
        print(f'GFG source: official (practiceapi) @ {fetched_at} ({cache_info})')
        return StatsResult(total, rows, source='official', authoritative=True, fetched_at=fetched_at, cache_info=cache_info, is_cached=is_cached)
    except Exception as exc:
        errors.append(f'official: {exc}')
        print(f'::warning::GFG official API failed; trying fallback: {exc}')

    try:
        body, headers = fetch_response(GFG_FALLBACK_URL)
        total, rows = gfg_parse(json.loads(body))
        cache_info, is_cached = _describe_cache(headers)
        fetched_at = utc_now_iso()
        print(f'GFG source: fallback (tashif) @ {fetched_at} ({cache_info})')
        return StatsResult(total, rows, source='fallback', authoritative=False, fetched_at=fetched_at, cache_info=cache_info, is_cached=is_cached)
    except Exception as exc:
        errors.append(f'fallback: {exc}')
    raise RuntimeError('; '.join(errors))


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript'):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript') and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.parts.append(data.strip())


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
    pattern = re.compile(r'\bBasic\s*' + frac + r'\s*Core\s*' + frac + r'\s*Pro\s*' + frac, re.I)
    candidates = []
    for section in sections:
        for match in pattern.finditer(section):
            rows = [(label, int(value.replace(',', ''))) for label, value in zip(('Basic', 'Core', 'Pro'), match.groups())]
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
    if not isinstance(payload, dict) or payload.get('status') != 'success':
        raise ValueError('TUF API error')
    d = payload['data']
    raw = {k.lower(): v for k, v in d['byDifficulty'].items()}
    # Some responses contain unused zero-valued fields. Try each complete
    # set and accept only a set whose sum matches the reported total.
    for keys in (('basic', 'core', 'pro'), ('easy', 'medium', 'hard')):
        if all(k in raw for k in keys):
            try:
                return validate(d['totalSolved'], [(k.capitalize(), raw[k]) for k in keys])
            except ValueError:
                pass
    raise ValueError(f'TUF API total={d.get("totalSolved")}, difficulty={raw}')


def get_tuf():
    try:
        body, headers = fetch_response(f'https://takeuforward.org/profile/{TUF}')
        total, rows = tuf_html_parse(body)
        cache_info, is_cached = _describe_cache(headers)
        fetched_at = utc_now_iso()
        print(f'TUF source: official (public profile) @ {fetched_at} ({cache_info})')
        return StatsResult(total, rows, source='official', authoritative=True, fetched_at=fetched_at, cache_info=cache_info, is_cached=is_cached)
    except Exception as exc:
        print(f'::warning::TUF official profile parse failed; trying fallback API: {exc}')
    body, headers = fetch_response(f'https://tuf-stats.tashif.codes/{TUF}/stats')
    total, rows = tuf_api_parse(json.loads(body))
    cache_info, is_cached = _describe_cache(headers)
    fetched_at = utc_now_iso()
    print(f'TUF source: fallback (community API) @ {fetched_at} ({cache_info})')
    return StatsResult(total, rows, source='fallback', authoritative=False, fetched_at=fetched_at, cache_info=cache_info, is_cached=is_cached)


def read_existing_card(path):
    if not path.exists():
        return None
    text = path.read_text(encoding='utf-8')
    total_match = re.search(r'font-size="28"[^>]*>([\d,]+)</text>', text)
    if not total_match:
        return None
    total = int(total_match.group(1).replace(',', ''))
    row_matches = re.findall(
        r'<text[^>]*font-size="13"[^>]*>([^<]+)</text><text[^>]*font-size="16"[^>]*>([\d,]+)</text>',
        text,
    )
    if not row_matches:
        return None
    rows = [(label.replace('&amp;', '&'), int(val.replace(',', ''))) for label, val in row_matches]
    return total, rows


def render(platform, username, accent, total, rows):
    unknown = total is None
    value = '—' if unknown else f'{total:,}'
    row_markup = []
    for i, (label, n) in enumerate(rows):
        y = 119 + i * 26 if len(rows) == 4 else 119 + i * 35
        h = 23 if len(rows) == 4 else 29
        v = '—' if n is None else f'{n:,}'
        row_markup.append(
            f'<rect x="16" y="{y}" width="288" height="{h}" rx="5" fill="#151e2a"/>'
            f'<text x="27" y="{y+h/2+4}" font-size="13" font-weight="600" fill="{PALETTE[label]}">{escape(label)}</text>'
            f'<text x="290" y="{y+h/2+5}" text-anchor="end" font-size="16" font-weight="bold" fill="#e6edf3">{v}</text>'
        )
    subtitle = 'Awaiting first successful sync' if unknown else 'Total solved'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="320" height="236" viewBox="0 0 320 236" role="img" aria-label="{escape(platform)} statistics">\n'
        f'<rect x="1" y="1" width="318" height="234" rx="10" fill="#0d1117" stroke="#303d50" stroke-width="1.5"/>\n'
        f'<g font-family="Arial, Helvetica, sans-serif">\n'
        f'<text x="16" y="27" font-size="18" font-weight="bold" fill="{accent}">{escape(platform)}</text>\n'
        f'<text x="16" y="46" font-size="11" fill="#9ca9bc">{escape(username)}</text>\n'
        f'<line x1="16" x2="304" y1="58" y2="58" stroke="#303d50"/>\n'
        f'<text x="160" y="91" text-anchor="middle" font-size="28" font-weight="bold" fill="#f0f6fc">{value}</text>\n'
        f'<text x="160" y="107" text-anchor="middle" font-size="11" fill="#9ca9bc">{subtitle}</text>\n'
        f'{"".join(row_markup)}\n'
        f'</g></svg>\n'
    )


PLATFORMS = [
    ('gfg', 'GeeksforGeeks', GFG, '#52b788', get_gfg),
    ('tuf', 'takeUforward', TUF, '#fb6467', get_tuf),
]


def sync_platform(slug, name, user, accent, getter, root=ROOT):
    path = root / 'assets' / f'{slug}.svg'
    existing = read_existing_card(path)
    result = getter()
    if isinstance(result, tuple):
        # Support legacy 2-tuple returns in mocks/callers.
        total, rows = result
        result = StatsResult(total, rows, source='unknown', authoritative=True, fetched_at=utc_now_iso())

    if not result.authoritative and existing is not None:
        existing_total, existing_rows = existing
        if result.total < existing_total:
            raise ValueError(
                f'Refusing stale {result.source} fallback ({result.total} < existing {existing_total})'
            )
        if result.total == existing_total and result.rows != existing_rows and result.is_cached:
            raise ValueError(
                f'Refusing cached {result.source} fallback breakdown change at unchanged total ({result.total})'
            )

    svg = render(name, user, accent, result.total, result.rows)
    existing_svg = path.read_text(encoding='utf-8') if path.exists() else None
    if existing_svg == svg:
        print(f'{name}: unchanged ({result.total}) [{result.source} @ {result.fetched_at}]')
        return False

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg, encoding='utf-8')
    prev_label = existing[0] if existing is not None else 'none'
    print(f'{name}: updated {prev_label} -> {result.total} [{result.source} @ {result.fetched_at}] — {result.rows}')
    return True


def main(root=ROOT):
    failed = []
    for slug, name, user, accent, getter in PLATFORMS:
        try:
            sync_platform(slug, name, user, accent, getter, root=root)
        except Exception as exc:
            failed.append(name)
            print(f'::warning::{name} update failed; keeping previous card: {exc}')
    return bool(failed)


if __name__ == '__main__':
    sys.exit(main())
