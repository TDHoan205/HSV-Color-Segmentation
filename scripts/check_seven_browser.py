"""Browser smoke check with the seven originals; screenshots and JS errors saved."""
import json
import threading
from werkzeug.serving import make_server
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from playwright.sync_api import sync_playwright
from scripts.prepare_current_dataset import prepare
import main

if __name__=='__main__':
    out=ROOT/'results/seven_image_checks'
    out.mkdir(parents=True,exist_ok=True)
    checks=[]
    server=make_server('127.0.0.1', 5051, main.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        for r in prepare():
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto('http://127.0.0.1:5051',wait_until='networkidle')
            page.locator('#imageInput').set_input_files(str(ROOT/r['image_path']))
            page.wait_for_function('currentSessionId !== null')
            page.evaluate("switchTab('hsv')")
            page.evaluate('(color) => selectColor(color)',r['target_color_id'])
            page.locator('button[onclick="processImage()"]').first.click()
            page.wait_for_function('currentRunId !== null && !singleBusy')
            page.wait_for_function("document.getElementById('segmentedImage').naturalWidth > 0")
            page.screenshot(path=str(out/r['sample_id']/'browser_processing.png'),full_page=True)
            page.evaluate("switchTab('filter')")
            page.locator('#median_kernel').select_option('3')
            page.locator('#medianApplyBtn').click()
            page.wait_for_function('currentRunId !== null && !singleBusy')
            page.evaluate("switchTab('morph')")
            page.locator('#use_opening').check()
            page.locator('#morphApplyBtn').click()
            page.wait_for_function('currentRunId !== null && !singleBusy')
            page.evaluate("switchTab('results')")
            with page.expect_download() as download:
                page.locator('#exportZipBtn').click()
            assert download.value.suggested_filename.endswith('.zip')
            assert not errors,errors
            checks.append({'image':r['image_path'],'upload_process_median_morph_export':'passed','javascript_errors':errors})
            print('Browser OK',r['sample_id'],flush=True)
        browser.close()
    (out/'browser_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
