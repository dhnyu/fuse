"""Exercise the actual browser and HTTP handler together, including shared state."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
from fuse_paths import browser_target
origin,proof=browser_target("context_final")
with sync_playwright() as pw:
    browser=pw.chromium.launch(args=['--no-sandbox'])
    p=browser.new_page(viewport={'width':1840,'height':1230})
    p.set_default_timeout(180000)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    def run(fn):
        with p.expect_response(lambda r:'/context?' in r.url and 'panels=' in r.url) as resp:fn()
        r=resp.value
        assert r.ok,r.text()[:300]
        v=r.json()
        p.wait_for_function("!document.querySelector('#cxMsg').innerText.includes('추론 중') && document.querySelector('#cxCards canvas')")
        assert p.locator('#cxCards article').count()==len(v['panels'])
        # A layout rule for legacy thumbnails must not stretch geographic maps.
        dimensions=p.locator('#cxCards canvas').evaluate_all("""maps=>maps.map(m=>{
          const b=m.getBoundingClientRect(); return [b.width,b.height];
        })""")
        assert len(dimensions)>=len(v['panels']) and all(
            width>0 and abs(width-height)<1 and abs(width-dimensions[0][0])<1
            for width,height in dimensions),dimensions
        print(v['q'],v['n'],[c.get('condition') for c in v['panels']],flush=True)
        return v
    start=run(lambda:p.goto(origin+'?tab=context'))
    for i,n in enumerate([5,6,4,4,6,6,5,2],7):
        v=run(lambda:p.select_option('#cxpreset',index=i))
        assert v['q']==start['q'] and len(v['panels'])==n
        if i==11:
            notes=p.locator('#cxCards .modeNote').all_text_contents()
            assert notes[1:4]==['자기 의미 제공','자기 의미만 마스킹','자기 의미 0 · 표시 꺼짐']
        if i==12:
            assert '입력 Δx 반전' in p.locator('#cxCards .modeNote').all_text_contents()
        if i in [9,11,12,13]:p.screenshot(path=proof/f'audit{i}.png')
    p.select_option('#cxrun0','C5-3L_4_3_1_101_all')
    p.select_option('#cxep0','15')
    p.select_option('#cxcondition0','180')
    p.select_option('#cxcriterion1','same')
    v=run(lambda:p.click('#cxApply'))
    w=run(lambda:p.reload())
    assert w['panels']==v['panels']
    for k in ['Png','Csv']:
        with p.expect_download() as r:p.click('#cx'+k)
        assert r.value.path().stat().st_size>100
    images={'카페 쌍':'same_poi','동점 민감':'tie_case','방향 민감':'direction_case'}
    assert p.locator('#cxCases button').count()==13
    for i in range(p.locator('#cxCases button').count()):
        title=p.locator('#cxCases button').nth(i).inner_text()
        v=run(lambda i=i:p.locator('#cxCases button').nth(i).click())
        p.screenshot(path=proof/f'case{i}.png')
        if title in images:
            assert all(('second' in c)==title.endswith('쌍') for c in v['panels'])
            if title=='동점 민감':
                counts=[]
                for col,panel in enumerate(v['panels']):
                    block=p.locator('#cxCards article').nth(col)
                    m=v['maps'][panel['map']]
                    new,old=set(m['added']),set(m['removed'])
                    selected=set(v['pred'][panel['id']]['neighbors'])
                    assert block.locator('.cxTies b').all_text_contents()==[
                        '공통 '+str(len(selected-new)),'추가 '+str(len(new)),'제외 '+str(len(old))]
                    same={q[0] for q in m['points'] if q[1]==q[2]==0}
                    expected=[len(same&(selected-new)),len(same&new),len(same&old)]
                    shown=block.locator('.query canvas').get_attribute('data-coincident')
                    assert shown==','.join(map(str,expected)),(shown,expected)
                    counts.append(expected)
                assert any(x[1] and x[2] for x in counts)
                print('Coincident representatives',counts,flush=True)
            p.evaluate("document.querySelector('#cxMsg').scrollIntoView()")
            clip=p.evaluate("""() => {
              const msg=document.querySelector('#cxMsg').getBoundingClientRect();
              const cards=document.querySelector('#cxCards');
              if(cards.scrollWidth>cards.clientWidth+1) throw Error('comparison columns clipped');
              const bottom=Math.max(...Array.from(cards.children, el =>
                el.querySelector(':scope > .hit').getBoundingClientRect().bottom));
              return {x:msg.x,y:Math.max(0,msg.y),width:msg.width,
                      height:Math.min(innerHeight,bottom)-Math.max(0,msg.y)};
            }""")
            p.screenshot(path=proof/(images[title]+'.png'),clip=clip)
    assert all((proof/(key+'.png')).stat().st_size>10000 for key in images.values())
    p.locator('#cxStats summary').first.click()
    p.wait_for_selector('#cxNumbers tbody tr')
    assert '3시드 비용과 검증 손실' in p.locator('#cxNumbers').inner_text()
    p.select_option('#cxWhich','C5-3L_4_3_1_152973715_all')
    assert not errors,errors
    browser.close()
    print('PASS')
