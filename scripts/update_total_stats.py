"""Build the combined card from the three existing last-known-good SVGs."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = ("leetcode", "gfg", "tuf")
URL = "https://raw.githubusercontent.com/22054204/22054204/main/assets/total.svg"


def read_total(path):
    root = ET.parse(path).getroot()
    labels = [element.text or "" for element in root.iter()
              if element.tag == "{http://www.w3.org/2000/svg}text"]
    positions = [i for i, label in enumerate(labels) if label.strip() == "Total solved"]
    if len(positions) != 1 or positions[0] == 0:
        raise ValueError(f"Missing or ambiguous total in {path}")
    raw = labels[positions[0] - 1].strip()
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)", raw):
        raise ValueError(f"Invalid total in {path}: {raw!r}")
    return int(raw.replace(",", ""))


def render(lc, gfg, tuf):
    total = lc + gfg + tuf
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="660" height="154" viewBox="0 0 660 154" role="img" aria-labelledby="title desc">
<title id="title">Total problems solved: {total:,}</title>
<desc id="desc">LeetCode {lc:,}, GeeksforGeeks {gfg:,}, takeUforward {tuf:,}. Combined platform counts; problems may overlap.</desc>
<rect x="2" y="2" width="656" height="150" rx="12" fill="#0d1117" stroke="#303d50" stroke-width="1.5"/>
<g font-family="Arial, Helvetica, sans-serif" text-anchor="middle">
<text x="330" y="27" font-size="15" font-weight="bold" fill="#9ca9bc">TOTAL PROBLEMS SOLVED</text>
<text x="330" y="67" font-size="36" font-weight="bold" fill="#58a6ff">{total:,}</text>
<line x1="25" x2="635" y1="82" y2="82" stroke="#303d50"/>
<text x="120" y="106" font-size="13" fill="#ffb454">LeetCode</text>
<text x="330" y="106" font-size="13" fill="#52b788">GeeksforGeeks</text>
<text x="540" y="106" font-size="13" fill="#fb6467">takeUforward</text>
<text x="120" y="130" font-size="20" font-weight="bold" fill="#e6edf3">{lc:,}</text>
<text x="330" y="130" font-size="20" font-weight="bold" fill="#e6edf3">{gfg:,}</text>
<text x="540" y="130" font-size="20" font-weight="bold" fill="#e6edf3">{tuf:,}</text>
<text x="330" y="145" font-size="9" fill="#9ca9bc">Combined platform counts (may include overlapping problems)</text>
</g>
</svg>
'''


def sync(root=ROOT):
    counts = tuple(read_total(root / "assets" / f"{name}.svg") for name in PLATFORMS)
    svg = render(*counts)
    version = "-".join(map(str, counts))
    readme_path = root / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    pattern = r'src="' + re.escape(URL) + r'(?:\?v=[0-9-]+)?"'
    updated, matches = re.subn(pattern, f'src="{URL}?v={version}"', readme)
    if matches != 1:
        raise ValueError("Expected exactly one total card link in README.md")
    # Validate all input and the link before writing anything.
    card = root / "assets" / "total.svg"
    if not card.exists() or card.read_text(encoding="utf-8") != svg:
        card.write_text(svg, encoding="utf-8")
    if updated != readme:
        readme_path.write_text(updated, encoding="utf-8")
    print(f"Combined total: {counts[0]} + {counts[1]} + {counts[2]} = {sum(counts)}")
    return sum(counts)


if __name__ == "__main__":
    sync()
