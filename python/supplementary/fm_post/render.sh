#!/usr/bin/env bash
set -e
style="$PWD/$P/style.html"
cd "$REPORT"
pandoc -f gfm --standalone --toc --toc-depth=2 --embed-resources --metadata lang=ko --metadata title='서울 500 m Original FM의 학습과 검색 이웃 변화' -H "$style" FINAL_REPORT.md -o FINAL_REPORT.html
sed -i "s/[[:blank:]]*$//" FINAL_REPORT.html
python - <<'PY'
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(args=['--no-sandbox'])
    p=b.new_page(offline=True)
    p.goto(Path('FINAL_REPORT.html').resolve().as_uri(),timeout=60000)
    print('images tables sections',*[p.locator(s).count() for s in ('img','table','h2')])
    assert p.locator('h2').count()==17 and p.locator('img').count()==13
    assert p.evaluate("Array.from(document.images).every(i=>i.naturalWidth>1500 && i.src.startsWith('data:image/'))")
    p.locator('img').first.click()
    assert p.locator('img.full').count()==1
    b.close()
PY
