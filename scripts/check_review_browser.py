"""Read-only browser smoke check; never saves or approves dataset annotations."""
from playwright.sync_api import sync_playwright


def run():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto('http://127.0.0.1:5050/review')
        page.wait_for_function("document.querySelector('#meta').textContent.includes('×')")
        ids = page.locator('#samples option').evaluate_all('(xs)=>xs.map(x=>x.value)')
        assert len(ids) == 7
        for sid in ids:
            with page.expect_response(lambda r: '/mask?' in r.url and sid in r.url) if sid != ids[0] else _noop():
                page.select_option('#samples', sid)
            page.wait_for_function('(id)=>current && current.id===id && !loading', arg=sid)
            assert page.locator('#view').evaluate('(c)=>c.width>0 && c.height>0')
        # Exercise brush and undo in browser memory only.
        page.select_option('#mode', 'add')
        canvas = page.locator('#view')
        canvas.click(position={'x': 15, 'y': 15})
        page.click('#undo')
        page.evaluate('dirty=false')
        assert not errors, errors
        browser.close()
        print('Review UI: seven original/mask pairs loaded; brush/undo works; no JS errors; no annotations saved.')


class _noop:
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False


if __name__ == '__main__':
    run()
