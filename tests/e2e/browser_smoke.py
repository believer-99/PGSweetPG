"""Real Chromium end-to-end smoke checks; starts its own local server.

External basemap tiles are blocked intentionally: this checks local UI/Leaflet
state without relying on or generating traffic to third-party tile servers.
"""
from contextlib import contextmanager
from pathlib import Path
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / '.artifacts'


@contextmanager
def local_server():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, OPENAI_API_KEY='', GEMINI_API_KEY='')
    proc = subprocess.Popen(
        [sys.executable, '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', str(port)],
        cwd=ROOT, env=env,
    )
    url = f'http://127.0.0.1:{port}'
    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError('Uvicorn exited before becoming ready')
            try:
                with urllib.request.urlopen(url + '/api/config', timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                pass
            time.sleep(0.1)
        else:
            raise RuntimeError('Local server did not become ready')
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def run(url):
    ARTIFACTS.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        binary = os.getenv('PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH')
        browser = pw.chromium.launch(**({'executable_path': binary} if binary else {}))
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.route('https://tile.openstreetmap.org/**', lambda route: route.abort())
        try:
            page.goto(url, wait_until='domcontentloaded')
            expect(page).to_have_title('PGSweetPG — Find your home base')
            expect(page.locator('.listing')).to_have_count(15)
            expect(page.locator('#map .price-pin')).to_have_count(15)
            expect(page.locator('#dataset-badge')).to_contain_text('Synthetic')
            expect(page.locator('#map')).to_have_class(re.compile('leaflet-container'))
            page.screenshot(path=str(ARTIFACTS / 'desktop.png'))
            print('PASS: desktop startup, 15 ranked cards and 15 Leaflet pins', flush=True)

            with page.expect_response(lambda res: '/api/parse' in res.url and res.ok):
                page.locator('[data-query]').first.click()
            expect(page.locator('#budget')).to_have_value('12000')
            expect(page.locator('#room')).to_have_value('single')
            expect(page.locator('#required [data-chip="wifi"]')).to_have_attribute('aria-pressed', 'true')
            expect(page.locator('.listing')).to_have_count(1)
            page.locator('.listing h3').first.click()
            expect(page.locator('#detail')).to_be_visible()
            expect(page.locator('#detail')).to_contain_text('Why it ranks here')
            page.locator('#detail-save').click()
            expect(page.locator('#short-count')).to_have_text('1')
            page.locator('#detail .close').click()
            expect(page.locator('#detail')).not_to_be_visible()
            print('PASS: natural-language filtering, property details and shortlist', flush=True)

            page.locator('#assistant-open').click()
            expect(page.locator('#assistant-chat')).to_be_visible()
            page.locator('#assistant-query').fill('Prefer metro nearby')
            with page.expect_response(lambda res: '/api/chat' in res.url and res.ok):
                page.locator('#assistant-send').click()
            expect(page.locator('#chat-messages')).to_contain_text('matching records')
            page.locator('#assistant-close').click()
            page.locator('#reset').click()
            expect(page.locator('.listing')).to_have_count(15)
            page.locator('#assistant-open').click()
            page.locator('[data-chat="Show top 5"]').click()
            expect(page.locator('.listing')).to_have_count(5)
            expect(page.locator('#map .price-pin')).to_have_count(5)
            page.locator('[data-chat="Highlight result 1"]').click()
            expect(page.locator('.listing.selected')).to_have_count(1)
            expect(page.locator('#map .price-pin.active')).to_have_count(1)
            # The non-modal assistant leaves list and map controls clickable.
            page.locator('#fit').click()
            page.locator('[data-chat="Show all results"]').click()
            expect(page.locator('.listing')).to_have_count(15)
            expect(page.locator('#map .price-pin')).to_have_count(15)
            page.locator('#assistant-close').click()
            print('PASS: assistant updates filters, limits map pins, highlights a matched result and restores the list', flush=True)

            page.locator('#reset').click()
            expect(page.locator('.listing')).to_have_count(15)
            with page.expect_response(lambda res: '/api/compare' in res.url and res.ok):
                page.locator('#shortlist').click()
            expect(page.locator('#compare')).to_be_visible()
            expect(page.locator('.compare-card')).to_have_count(2)
            expect(page.locator('#compare-content')).to_contain_text('informative trade-off')
            with page.expect_response(lambda res: '/api/feedback' in res.url and res.ok):
                page.locator('#pair [data-pick="0"]').click()
            expect(page.locator('#compare')).not_to_be_visible()
            expect(page.locator('#toast')).to_contain_text('Preferences updated')
            print('PASS: pairwise feedback updates the ranking', flush=True)

            page.locator('#city').select_option('Gurugram')
            expect(page.locator('#result-location')).to_contain_text('GURUGRAM')
            expect(page.locator('.listing')).to_have_count(15)
            page.locator('#mode').select_option('live')
            expect(page.locator('#dataset-badge')).to_contain_text('Open-data prospects')
            expect(page.locator('.listing')).to_have_count(10)
            expect(page.locator('.listing').first).to_contain_text('Unknown')
            print('PASS: city switching and separation of real and synthetic data', flush=True)

            page.locator('#mode').select_option('demo')
            expect(page.locator('.listing')).to_have_count(15)
            page.set_viewport_size({'width': 390, 'height': 844})
            page.wait_for_function('''() => {const m=document.querySelector('#map').getBoundingClientRect(); const pins=[...document.querySelectorAll('#map .price-pin')];return pins.length===15&&pins.every(p=>{const r=p.getBoundingClientRect();return r.left>=m.left-2&&r.right<=m.right+2&&r.top>=m.top-2&&r.bottom<=m.bottom+2})}''')
            page.evaluate('window.scrollTo(0, 0)')
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Mobile horizontal overflow'
            expect(page.get_by_role('heading', name='Find your home base.')).to_be_visible()
            page.screenshot(path=str(ARTIFACTS / 'mobile.png'))
            expect(page.locator('#filters')).not_to_be_visible()
            page.locator('#filter-toggle').click()
            expect(page.locator('#filters')).to_be_visible()
            expect(page.locator('#filter-toggle')).to_have_attribute('aria-expanded', 'true')
            page.locator('#apply').click()
            expect(page.locator('#filters')).not_to_be_visible()
            expect(page.locator('#filter-toggle')).to_have_attribute('aria-expanded', 'false')
            assert not errors, f'Unexpected browser JavaScript errors: {errors}'
            print('PASS: mobile viewport and no uncaught browser JavaScript exceptions', flush=True)
        except Exception:
            page.screenshot(path=str(ARTIFACTS / 'failure.png'))
            raise
        finally:
            browser.close()


if __name__ == '__main__':
    # Optional explicit deployed URL for post-deployment smoke checks. The
    # deployed instance must run in local-parser mode for deterministic results.
    if len(sys.argv) > 1:
        run(sys.argv[1].rstrip('/'))
    else:
        with local_server() as base:
            run(base)
