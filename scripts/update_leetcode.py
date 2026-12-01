import json
import math
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

USERNAME = 'ranjan_22054204'
OUTPUT = Path(__file__).resolve().parents[1] / 'assets' / 'leetcode.svg'
QUERY = '''query SolvedCounts($username: String!) {
  matchedUser(username: $username) {
    submitStatsGlobal { acSubmissionNum { difficulty count } }
  }
}'''


def get_counts():
    request = Request('https://leetcode.com/graphql/', data=json.dumps({
        'query': QUERY, 'variables': {'username': USERNAME}
    }).encode(), headers={
        'Content-Type': 'application/json', 'Accept': 'application/json',
        'User-Agent': 'Mozilla/5.0', 'Referer': 'https://leetcode.com/',
        'Origin': 'https://leetcode.com'
    })
    for attempt in range(3):
        try:
            with urlopen(request, timeout=25) as response:
                data = json.load(response)
            if data.get('errors'):
                raise ValueError(data['errors'])
            rows = data['data']['matchedUser']['submitStatsGlobal']['acSubmissionNum']
            counts = {r['difficulty']: r['count'] for r in rows}
            if any(type(counts[k]) is not int or counts[k] < 0 for k in ('All', 'Easy', 'Medium', 'Hard')):
                raise ValueError('Invalid counts')
            if counts['All'] != sum(counts[k] for k in ('Easy', 'Medium', 'Hard')):
                raise ValueError('Inconsistent counts')
            return counts
        except HTTPError as e:
            if attempt == 2 or e.code in (400, 401, 403, 404):
                raise RuntimeError('LeetCode fetch failed; keeping last successful SVG') from e
            retry_after = e.headers.get('Retry-After') if e.headers else None
            delay = min(20, int(retry_after)) if retry_after and retry_after.isdigit() else 5 * (attempt + 1)
            time.sleep(delay)
        except Exception as e:
            if attempt == 2:
                raise RuntimeError('LeetCode fetch failed; keeping last successful SVG') from e
            time.sleep(5 * (attempt + 1))


def render(counts):
    total = counts['All']
    colors = [('Easy', '#2ec4a6'), ('Medium', '#ffb454'), ('Hard', '#f07178')]
    circumference = 2 * math.pi * 63
    offset = 0
    arcs, rows = [], []
    for i, (label, color) in enumerate(colors):
        n = counts[label]
        segment = circumference * n / total if total else 0
        if segment > 0:
            length = max(0.5, segment - min(4, segment / 2))
            arcs.append(f'<circle cx="118" cy="159" r="63" fill="none" stroke="{color}" stroke-width="9" stroke-dasharray="{length:.3f} {circumference-length:.3f}" stroke-dashoffset="{-offset:.3f}" transform="rotate(-90 118 159)"/>')
        offset += segment
        y = 91 + i * 47
        rows.append(f'''<rect x="222" y="{y}" width="410" height="39" rx="6" fill="#151e2a"/>
<circle cx="242" cy="{y+19}" r="4" fill="{color}"/>
<text x="258" y="{y+25}" font-size="16" font-weight="600" fill="{color}">{label}</text>
<text x="610" y="{y+27}" text-anchor="end" font-size="23" font-weight="bold" fill="#e6edf3">{n:,}</text>''')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="660" height="250" viewBox="0 0 660 250" role="img" aria-labelledby="title desc">
<title id="title">LeetCode statistics for {USERNAME}</title>
<desc id="desc">{total} total solved: {counts['Easy']} Easy, {counts['Medium']} Medium, {counts['Hard']} Hard. The ring shows the distribution of solved problems.</desc>
<rect x="2" y="2" width="656" height="246" rx="12" fill="#0d1117" stroke="#303d50" stroke-width="1.5"/>
<g transform="translate(25,20)" stroke-linecap="round" stroke-linejoin="round" fill="none" stroke-width="4">
<path d="M22 0 L5 17 Q-1 23 5 29 L17 41 Q23 47 30 41 L36 35" stroke="#ffa116"/>
<path d="M11 23 H39" stroke="#e6edf3"/>
<path d="M22 0 L12 10" stroke="#e6edf3"/>
</g>
<g font-family="Arial, Helvetica, sans-serif">
<text x="82" y="40" font-size="22" font-weight="bold" fill="#e6edf3" font-family="monospace">{USERNAME}</text>
<text x="83" y="59" font-size="12" fill="#8b949e">LeetCode · Problem Solving</text>
<line x1="25" x2="635" y1="77" y2="77" stroke="#263141"/>
<circle cx="118" cy="159" r="63" fill="none" stroke="#212c3a" stroke-width="9"/>
{''.join(arcs)}
<text x="118" y="164" text-anchor="middle" font-size="41" font-weight="bold" fill="#f0f6fc">{total:,}</text>
<text x="118" y="185" text-anchor="middle" font-size="12" fill="#8b949e">Total solved</text>
{''.join(rows)}
</g>
</svg>\n'''


if __name__ == '__main__':
    counts = get_counts()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(render(counts), encoding='utf-8')
    print(f'Updated {OUTPUT}: {counts}')
