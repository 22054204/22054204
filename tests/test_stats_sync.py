from email.message import Message
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / 'scripts'))

import update_extra_stats as ues  # noqa: E402


def make_http_error(url, code, headers_dict=None):
    hdrs = Message()
    for k, v in (headers_dict or {}).items():
        hdrs[k] = v
    return HTTPError(url, code, f'HTTP {code}', hdrs, None)


def official_gfg_payload(school=0, basic=15, easy=11, medium=14, hard=0, total=None):
    result = {}
    for name, count in (
        ('School', school),
        ('Basic', basic),
        ('Easy', easy),
        ('Medium', medium),
        ('Hard', hard),
    ):
        if count > 0:
            result[name] = {f'id_{name}_{i}': {'slug': f'p-{i}'} for i in range(count)}
    if total is None:
        total = school + basic + easy + medium + hard
    return {'status': 'success', 'message': '', 'count': total, 'result': result}


def fallback_gfg_payload(school=0, basic=7, easy=10, medium=14, hard=0, total=None):
    if total is None:
        total = school + basic + easy + medium + hard
    return {
        'status': 'success',
        'message': 'retrieved',
        'platform': 'gfg',
        'username': 'ranjan22054204',
        'data': {
            'totalSolved': total,
            'byDifficulty': {
                'school': school,
                'basic': basic,
                'easy': easy,
                'medium': medium,
                'hard': hard,
            },
        },
    }


def git_blob_hash(content_bytes):
    header = f'blob {len(content_bytes)}\0'.encode('utf-8')
    return hashlib.sha1(header + content_bytes).hexdigest()


class TestStatsSync(unittest.TestCase):
    def test_01_valid_official_platform_response(self):
        payload = official_gfg_payload(school=0, basic=15, easy=11, medium=14, hard=0)
        total, rows = ues.gfg_official_parse(payload)
        self.assertEqual(total, 40)
        self.assertEqual(rows, [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)])

        payload_with_school = official_gfg_payload(school=2, basic=13, easy=11, medium=14, hard=1)
        total2, rows2 = ues.gfg_official_parse(payload_with_school)
        self.assertEqual(total2, 41)
        self.assertEqual(rows2, [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 1)])

    def test_02_valid_third_party_fallback_response(self):
        with patch.object(
            ues,
            'fetch_response',
            side_effect=[
                URLError('official down'),
                (json.dumps(fallback_gfg_payload(school=1, basic=7, easy=10, medium=14, hard=0)), {'x-cache': 'MISS'}),
            ],
        ):
            res = ues.get_gfg()
        self.assertEqual(res.source, 'fallback')
        self.assertFalse(res.authoritative)
        self.assertEqual(res.total, 32)
        self.assertEqual(res.rows, [('School / Basic', 8), ('Easy', 10), ('Medium', 14), ('Hard', 0)])

        tuf_total, tuf_rows = ues.tuf_api_parse({
            'status': 'success',
            'data': {'totalSolved': 61, 'byDifficulty': {'basic': 12, 'core': 40, 'pro': 9}},
        })
        self.assertEqual(tuf_total, 61)
        self.assertEqual(tuf_rows, [('Basic', 12), ('Core', 40), ('Pro', 9)])

    def test_03_updated_solved_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svg_path = root / 'assets' / 'gfg.svg'
            svg_path.parent.mkdir(parents=True)
            old_svg = ues.render('GeeksforGeeks', 'ranjan22054204', '#52b788', 31, [('School / Basic', 7), ('Easy', 10), ('Medium', 14), ('Hard', 0)])
            svg_path.write_text(old_svg, encoding='utf-8')

            getter = lambda: ues.StatsResult(40, [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)], source='official', authoritative=True, fetched_at='2026-12-04T11:35:00Z')
            changed = ues.sync_platform('gfg', 'GeeksforGeeks', 'ranjan22054204', '#52b788', getter, root=root)
            self.assertTrue(changed)
            parsed = ues.read_existing_card(svg_path)
            self.assertEqual(parsed, (40, [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)]))

    def test_04_unchanged_solved_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svg_path = root / 'assets' / 'gfg.svg'
            svg_path.parent.mkdir(parents=True)
            rows = [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)]
            svg_path.write_text(ues.render('GeeksforGeeks', 'ranjan22054204', '#52b788', 40, rows), encoding='utf-8')
            before_bytes = svg_path.read_bytes()

            getter = lambda: ues.StatsResult(40, rows, source='official', authoritative=True, fetched_at='2026-12-04T11:35:00Z')
            changed = ues.sync_platform('gfg', 'GeeksforGeeks', 'ranjan22054204', '#52b788', getter, root=root)
            self.assertFalse(changed)
            self.assertEqual(svg_path.read_bytes(), before_bytes)

    def test_05_updated_difficulty_breakdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svg_path = root / 'assets' / 'gfg.svg'
            svg_path.parent.mkdir(parents=True)
            svg_path.write_text(
                ues.render('GeeksforGeeks', 'ranjan22054204', '#52b788', 40, [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)]),
                encoding='utf-8',
            )
            new_rows = [('School / Basic', 14), ('Easy', 12), ('Medium', 14), ('Hard', 0)]
            getter = lambda: ues.StatsResult(40, new_rows, source='official', authoritative=True, fetched_at='2026-12-04T11:35:00Z')
            changed = ues.sync_platform('gfg', 'GeeksforGeeks', 'ranjan22054204', '#52b788', getter, root=root)
            self.assertTrue(changed)
            self.assertEqual(ues.read_existing_card(svg_path), (40, new_rows))

    def test_06_missing_difficulty_fields(self):
        # Fallback payload missing 'school' must not silently assume 0.
        incomplete_fallback = {
            'status': 'success',
            'data': {'totalSolved': 24, 'byDifficulty': {'easy': 10, 'medium': 14, 'hard': 0}},
        }
        with self.assertRaises(ValueError):
            ues.gfg_parse(incomplete_fallback)

        # Official payload with unexpected/renamed category must fail validation.
        unexpected_official = {'status': 'success', 'count': 40, 'result': {'UnknownCat': {'1': {}}}}
        with self.assertRaises(ValueError):
            ues.gfg_official_parse(unexpected_official)

    def test_07_incorrect_difficulty_totals(self):
        with self.assertRaises(ValueError):
            ues.gfg_official_parse(official_gfg_payload(basic=15, easy=11, medium=14, total=99))
        with self.assertRaises(ValueError):
            ues.gfg_parse(fallback_gfg_payload(basic=7, easy=10, medium=14, total=40))

    def test_08_malformed_json_or_html_responses(self):
        with patch.object(
            ues,
            'fetch_response',
            side_effect=[
                ('{not valid json', {}),
                ('<html>oops</html>', {}),
            ],
        ):
            with self.assertRaises(RuntimeError):
                ues.get_gfg()

        with self.assertRaises(ValueError):
            ues.tuf_html_parse('<html><body><p>Malformed profile</p></body></html>')

    def test_09_empty_api_responses(self):
        for empty in ('', '{}'):
            with patch.object(
                ues,
                'fetch_response',
                side_effect=[
                    (empty, {}),
                    (empty, {}),
                ],
            ):
                with self.assertRaises(RuntimeError):
                    ues.get_gfg()

    def test_10_temporary_server_failures(self):
        class FakeResp:
            headers = {'Content-Type': 'application/json'}
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def read(self): return json.dumps(official_gfg_payload()).encode('utf-8')

        calls = {'n': 0}
        def fake_urlopen(req, timeout=25):
            calls['n'] += 1
            if calls['n'] < 3:
                raise make_http_error(req.full_url, 503)
            return FakeResp()

        with patch.object(ues, 'urlopen', side_effect=fake_urlopen), patch.object(ues.time, 'sleep') as sleep_mock:
            body, _ = ues.fetch_response(ues.GFG_OFFICIAL_URL, method='POST', data=b'{}')
        self.assertEqual(calls['n'], 3)
        self.assertEqual(sleep_mock.call_count, 2)
        self.assertEqual(ues.gfg_official_parse(json.loads(body))[0], 40)

    def test_11_network_timeouts(self):
        with patch.object(ues, 'urlopen', side_effect=TimeoutError('timed out')), patch.object(ues.time, 'sleep'):
            with self.assertRaises(TimeoutError):
                ues.fetch_response(ues.GFG_OFFICIAL_URL)

    def test_12_rate_limited_responses(self):
        class FakeResp:
            headers = {'Content-Type': 'application/json'}
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def read(self): return json.dumps(official_gfg_payload()).encode('utf-8')

        calls = {'n': 0}
        def fake_urlopen(req, timeout=25):
            calls['n'] += 1
            if calls['n'] == 1:
                raise make_http_error(req.full_url, 429, {'Retry-After': '7'})
            return FakeResp()

        with patch.object(ues, 'urlopen', side_effect=fake_urlopen), patch.object(ues.time, 'sleep') as sleep_mock:
            ues.fetch_response(ues.GFG_OFFICIAL_URL)
        sleep_mock.assert_called_once_with(7)

    def test_13_stale_fallback_responses_do_not_overwrite_newer_verified_stats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svg_path = root / 'assets' / 'gfg.svg'
            svg_path.parent.mkdir(parents=True)
            verified_rows = [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)]
            svg_path.write_text(ues.render('GeeksforGeeks', 'ranjan22054204', '#52b788', 40, verified_rows), encoding='utf-8')
            before_bytes = svg_path.read_bytes()

            stale_getter = lambda: ues.StatsResult(
                31,
                [('School / Basic', 7), ('Easy', 10), ('Medium', 14), ('Hard', 0)],
                source='fallback',
                authoritative=False,
                fetched_at='2026-12-04T11:35:00Z',
                cache_info='x-cache=HIT',
                is_cached=True,
            )
            with self.assertRaises(ValueError):
                ues.sync_platform('gfg', 'GeeksforGeeks', 'ranjan22054204', '#52b788', stale_getter, root=root)
            self.assertEqual(svg_path.read_bytes(), before_bytes)

    def test_14_preservation_of_previously_valid_statistics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svg_path = root / 'assets' / 'gfg.svg'
            svg_path.parent.mkdir(parents=True)
            rows = [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)]
            svg_path.write_text(ues.render('GeeksforGeeks', 'ranjan22054204', '#52b788', 40, rows), encoding='utf-8')
            before_bytes = svg_path.read_bytes()

            failing_gfg = lambda: (_ for _ in ()).throw(RuntimeError('GFG down'))
            ok_tuf = lambda: ues.StatsResult(61, [('Basic', 12), ('Core', 40), ('Pro', 9)], source='official', authoritative=True, fetched_at='2026-12-04T11:35:00Z')
            with patch.object(ues, 'PLATFORMS', [
                ('gfg', 'GeeksforGeeks', 'ranjan22054204', '#52b788', failing_gfg),
                ('tuf', 'takeUforward', 'ranjan_22054204', '#fb6467', ok_tuf),
            ]):
                had_failure = ues.main(root=root)

            self.assertTrue(had_failure)
            self.assertEqual(svg_path.read_bytes(), before_bytes)
            self.assertEqual(ues.read_existing_card(root / 'assets' / 'tuf.svg')[0], 61)

    def test_15_legitimate_decrease_in_solved_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            svg_path = root / 'assets' / 'gfg.svg'
            svg_path.parent.mkdir(parents=True)
            svg_path.write_text(
                ues.render('GeeksforGeeks', 'ranjan22054204', '#52b788', 40, [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)]),
                encoding='utf-8',
            )
            dec_rows = [('School / Basic', 14), ('Easy', 11), ('Medium', 14), ('Hard', 0)]
            authoritative_getter = lambda: ues.StatsResult(39, dec_rows, source='official', authoritative=True, fetched_at='2026-12-04T11:35:00Z')
            changed = ues.sync_platform('gfg', 'GeeksforGeeks', 'ranjan22054204', '#52b788', authoritative_getter, root=root)
            self.assertTrue(changed)
            self.assertEqual(ues.read_existing_card(svg_path), (39, dec_rows))

    def test_16_correct_svg_regeneration(self):
        svg = ues.render('GeeksforGeeks', 'ranjan22054204', '#52b788', 40, [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)])
        root_elem = ET.fromstring(svg)
        self.assertEqual(root_elem.attrib['width'], '320')
        self.assertEqual(root_elem.attrib['height'], '236')
        self.assertIn('>40</text>', svg)
        self.assertIn('>School / Basic</text>', svg)
        self.assertIn('>15</text>', svg)
        self.assertIn('>11</text>', svg)
        self.assertIn('>14</text>', svg)
        self.assertIn('>0</text>', svg)

    def test_17_correct_readme_image_version_updates(self):
        readme = (REPO_ROOT / 'README.md').read_text(encoding='utf-8')
        new_svg = ues.render('GeeksforGeeks', 'ranjan22054204', '#52b788', 40, [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)])
        version = git_blob_hash(new_svg.encode('utf-8'))
        pattern = r'src="https://raw\.githubusercontent\.com/22054204/22054204/main/assets/gfg\.svg(\?v=[0-9a-f]+)?"'
        updated = re.sub(
            pattern,
            f'src="https://raw.githubusercontent.com/22054204/22054204/main/assets/gfg.svg?v={version}"',
            readme,
        )
        self.assertIn(f'assets/gfg.svg?v={version}"', updated)
        self.assertIn('assets/leetcode.svg?v=', updated)
        self.assertIn('assets/tuf.svg?v=', updated)

    def test_18_no_unnecessary_commits_when_statistics_remain_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'assets').mkdir()
            rows_gfg = [('School / Basic', 15), ('Easy', 11), ('Medium', 14), ('Hard', 0)]
            rows_tuf = [('Basic', 12), ('Core', 40), ('Pro', 9)]
            gfg_svg = ues.render('GeeksforGeeks', 'ranjan22054204', '#52b788', 40, rows_gfg)
            tuf_svg = ues.render('takeUforward', 'ranjan_22054204', '#fb6467', 61, rows_tuf)
            (root / 'assets' / 'gfg.svg').write_text(gfg_svg, encoding='utf-8')
            (root / 'assets' / 'tuf.svg').write_text(tuf_svg, encoding='utf-8')

            subprocess.run(['git', 'init'], cwd=root, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(['git', 'config', 'user.name', 'test'], cwd=root, check=True)
            subprocess.run(['git', 'config', 'user.email', 'test@example.com'], cwd=root, check=True)
            subprocess.run(['git', 'add', '.'], cwd=root, check=True)
            subprocess.run(['git', 'commit', '-m', 'init'], cwd=root, check=True, stdout=subprocess.DEVNULL)

            with patch.object(ues, 'PLATFORMS', [
                ('gfg', 'GeeksforGeeks', 'ranjan22054204', '#52b788', lambda: ues.StatsResult(40, rows_gfg, 'official', True, '2026-12-04T11:35:00Z')),
                ('tuf', 'takeUforward', 'ranjan_22054204', '#fb6467', lambda: ues.StatsResult(61, rows_tuf, 'official', True, '2026-12-04T11:35:00Z')),
            ]):
                had_failure = ues.main(root=root)

            self.assertFalse(had_failure)
            diff = subprocess.run(['git', 'diff', '--quiet'], cwd=root)
            self.assertEqual(diff.returncode, 0)


if __name__ == '__main__':
    unittest.main()
