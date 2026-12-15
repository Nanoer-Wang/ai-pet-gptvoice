from playwright.sync_api import sync_playwright
from pathlib import Path
import os
root=Path(__file__).resolve().parents[1]
url=(root/'src/garden/index.html').as_uri()+'#perch'
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('PET_TEST_CHROMIUM'))
    page=browser.new_page(viewport=dict(width=224,height=231))
    errors=[]
    page.on('pageerror',lambda err:errors.append(str(err)))
    page.goto(url)
    page.wait_for_selector('body[data-view=pet]')
    result=page.evaluate("""()=>{
        const now=new Date().setHours(12,0,0,0)
        const l=life()
        l.events=[]
        noteTurn(l,'chat',{text:'明天的天气如何'})
        noteTurn(l,'chat',{text:'明天我要考试，别提醒我'})
        if(l.events.length!==0)throw Error('unwanted event')
        noteTurn(l,'chat',{text:'明天要汇报论文，有点紧张'})
        if(l.events.length!==1)throw Error('missing event')
        l.events[0].at=now-1000
        l.lastCare=0
        const normal=routine(state,now,0)
        const nap=routine(state,now,260)
        const night=routine(state,new Date().setHours(23,1,0,0),0)
        l.mode='quiet'
        const quiet=routine(state,now,0)
        l.mode='focus'
        const focus=routine(state,now,0)
        l.mode='natural';l.care=false
        const off=routine(state,now,0)
        return [normal,nap,night,quiet,focus,off]
    }""")
    normal,nap,night,quiet,focus,off=result
    assert normal['due']['text']=='汇报论文' and '论文' not in normal['text']
    assert nap['act']=='nap' and focus is None and all('text' not in x for x in [night,quiet,off])
    page.evaluate("""async()=>{life().care=true;const now=new Date().setHours(12,0,0,0);
        Date.now=()=>now;nextAction=0;lastAction=now;await live()}""")
    assert page.evaluate('life().events[0].done') and page.evaluate('visitPending')
    page.set_viewport_size(dict(width=430,height=740))
    page.locator('#bubble').click()
    page.wait_for_selector('#growth[open]')
    assert '后来怎么样啦' in page.locator('#notes').inner_text()
    assert page.locator('#notes details button').count()==34
    page.locator('#notes summary').click()
    page.locator('#notes details button').filter(has_text='读书').click()
    assert page.locator('#pet').get_attribute('class')=='read'
    page.wait_for_timeout(500)
    assert not errors, errors
    print('PASS: explicit opt-out, event extraction, no leak, private follow-up, night, idle nap, quiet/focus, gallery x34')
    browser.close()
