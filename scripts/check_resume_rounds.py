"""Drive Pause and Resume through a real browser, two CLI builders, Git and a local reviewer."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.workspace import init_workspace
from scripts.capture_council_gaps import monitor
from scripts.check_hud_layout import serve
from scripts.check_pause_hud import GATE, SIZES, save_capture

BUILD = """
from pathlib import Path
import sys, time
name, prompt = sys.argv[1:]
output = Path(name + '.txt')
attempt = 2 if output.exists() else 1
assert 'Round %03d' % attempt in prompt and any(t in prompt for t in ('Check the index', 'Kiểm tra chỉ mục'))
if attempt == 2:
    assert output.read_text() == '1' and 'repair-index' in prompt
deadline = time.monotonic() + 90
while Path('../hold-' + str(attempt)).exists():
    if time.monotonic() >= deadline:
        raise TimeoutError('Browser did not release build')
    time.sleep(.05)
output.write_text(str(attempt))
Path('inbox/r%03d_%s.md' % (attempt, name)).write_text('STATUS: MISSION_COMPLETE')
print('Index version', attempt)
"""
REVIEW = """
from pathlib import Path
import json, sys
vi = "advisories in Vietnamese" in sys.argv[1]
version = Path('Alpha.txt').read_text()
assert version == Path('Beta.txt').read_text()
passed = version == '2'
print(json.dumps({'pass': passed, 'summary': ('Đã kiểm tra chỉ mục phiên bản ' if vi else 'Checked index version ') + version,
                  'score': 98 if passed else 45, 'strengths': [],
                  'blockers': [] if passed else ['Sửa chỉ mục (repair-index)' if vi else 'repair-index']}))
"""


def check(output):
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__).resolve(), GATE, *(root / 'darkbox_foundry' / name
             for name in ('sandbox.py', 'workspace.py', 'web.py', 'hud.py', 'judge.py'))]

    def hashes():
        return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}

    (output / 'report.json').unlink(missing_ok=True)
    before = hashes()
    reports, errors = {}, []
    for lang in ('en', 'vi'):
        commits, browser_version = trial(output, lang, errors, reports)
    assert before == hashes(), 'Sources changed during capture'
    assert not errors and all(not any(r[k] for k in ('overflow_px', 'clipped', 'low_contrast'))
                              for r in reports.values()), errors
    manifest = dict(ok=True, commits=commits, browser=browser_version, source_sha256=before,
                    min_contrast=4.5, captures=list(reports.values()))
    (output / 'report.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps(dict(ok=True, captures=len(reports), commits=commits)))


def trial(output, lang, errors, reports):
    vi = lang == 'vi'
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        base = Path(tmp)
        ws = base / 'work'
        options = dict(workspace_dir=ws, runs_archive_dir=base / 'runs', arsenal_dir=base / 'arsenal')
        init_workspace(**options, run_title='Kiểm tra chỉ mục' if vi else 'Index review', agent_count=2)
        options.update(ops_room_dir=base / 'ops', backend='local', ui_language=lang, report_language=lang,
                       builders=[AgentSpec(n, 'custom', str(base / n), binary=sys.executable,
                                           custom_args=['-c', BUILD, n, '{prompt}']) for n in ('Alpha', 'Beta')],
                       judges=[AgentSpec('Reviewer', 'custom', str(base / 'judge'), binary=sys.executable,
                                         custom_args=['-c', REVIEW, '{prompt}'])],
                       verify_cmd=[sys.executable, '-c', "from pathlib import Path; "
                                   "assert Path('Alpha.txt').read_text()==Path('Beta.txt').read_text()"])
        browser = pw.chromium.launch(executable_path=shutil.which('google-chrome') or shutil.which('chromium'))
        page = browser.new_page(viewport=dict(width=1440, height=900))
        page.set_default_timeout(18000)
        monitor(page, errors)
        loc = page.locator

        def capture(state):
            for width, height in SIZES:
                page.set_viewport_size(dict(width=width, height=height))
                expect(loc('html')).to_have_attribute('lang', lang)
                page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
                page.wait_for_timeout(250)
                if state == 'repair':
                    expect(loc('.builder-card.working')).to_have_count(2)
                if state == 'paused':
                    expect(loc('.builder-card.paused-idle')).to_have_count(2)
                    expect(loc('#judgeBtn')).to_be_disabled()
                    expect(loc('#judgeBtn')).to_have_attribute('title', re.compile('Resume' if lang == 'en' else 'Tiếp tục'))
                if state == 'passed':
                    expect(loc('#judgeBtn')).to_be_enabled()
                name = f'{state}-{lang}-{width}x{height}.png'
                save_capture(page, output, name, errors, reports)
                reports[name].update(lang=loc('html').get_attribute('lang'), state=state,
                                     verdict=loc('#councilPill').inner_text())
                if width == 390:
                    target = '#agents' if state == 'paused' else '#councilBox'
                    loc(target).evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
                    expect(loc(target)).to_be_in_viewport()
                    extra = f'{state}-detail-{lang}-{width}x{height}.png'
                    save_capture(page, output, extra, errors, reports)
                    reports[extra].update(lang=lang, state=state, selector=target)
                    page.evaluate("window.scrollTo({top:0,behavior:'instant'})")

        def toggle():
            with page.expect_response('**/api/toggle-pause') as response:
                loc('#pauseBtn').click()
            assert response.value.ok
            return response.value.json()

        holds = [base / f'hold-{n}' for n in (1, 2)]
        with serve('127.0.0.1', options) as url:
            for hold in holds:
                hold.touch()
            try:
                page.goto(url, wait_until='networkidle')
                loc('#humanInput').fill('Kiểm tra chỉ mục' if vi else 'Check the index')
                loc('#extraRounds').select_option('3')
                loc('#compose button.primary').click()
                expect(loc('.builder-card.working')).to_have_count(2, timeout=18000)
                assert toggle()['paused']
                holds[0].unlink()
                expect(loc('.builder-card.paused-idle')).to_have_count(2)
                page.reload(wait_until='networkidle')
                expect(loc('#pipeline div:nth-child(3).paused')).to_be_visible()
                capture('paused')
                subprocess.run([sys.executable, str(GATE), '--url', url, '--min-contrast', '4.5',
                                '--viewports', '1440x900,390x844', '--out', str(output / 'gate' / lang)], check=True)
                assert toggle()['resumed_stage'] == 'layer1_council'
                expect(loc('#councilPill')).to_have_text('KHÔNG ĐẠT' if vi else 'FAIL', timeout=18000)
                expect(loc('.builder-card.working')).to_have_count(2, timeout=18000)
                capture('repair')
                holds[1].unlink()
                expect(loc('#councilPill')).to_have_text('ĐẠT' if vi else 'PASS')
                expect(loc('#councilBox')).to_contain_text('Đã kiểm tra chỉ mục phiên bản 2' if vi else 'Checked index version 2')
                expect(loc('#pauseBtn')).to_be_disabled()
                capture('passed')
                board = (ws / 'BOARD.md').read_text()
                assert all(board.count(f'HOST GATE VERDICT — Round {n:03d}') == 1 for n in (1, 2))
                assert sorted(p.name for p in (ws / 'inbox/_merged').glob('*.md')) == [
                    f'r{n:03d}_{name}.md' for n in (1, 2) for name in ('Alpha', 'Beta')
                ]
                assert 'repair-index' in board
                assert not any((base / 'ops' / n).exists() for n in ('PAUSE_FOUNDRY', 'pause_checkpoint.json'))
                commits = subprocess.check_output(['git', 'log', '--format=%s'], cwd=ws, text=True).splitlines()
                assert commits[:2] == ['round 002', 'round 001'], commits
                return commits, browser.version
            except Exception:
                state = page.request.get(url + '/api/live').json()
                print({k:state.get(k) for k in ('worker_error','stop_reason','live_status')})
                print((ws / 'BOARD.md').read_text()[-1500:])
                raise
            finally:
                for hold in holds:
                    hold.unlink(missing_ok=True)
                browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('outbox/resume-matrix/browser'))
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    check(args.output)
