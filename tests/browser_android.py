"""Check actual packaged web UI against a local stand-in for the Android host."""
import os,tempfile,zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1]
repo=root
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    with zipfile.ZipFile(repo/'dist/Garden.apk') as apk:
        for name in ['index.html','garden.js','art.js','garden.css','garden.png','companion.js','perch.css']:
            assert apk.read('assets/'+name)==(repo/'src/garden'/name).read_bytes()
            apk.extract('assets/'+name,tmp)
        assert 'classes.dex' in apk.namelist()
    browser=p.chromium.launch(executable_path=os.environ.get('PET_TEST_CHROMIUM'))
    page=browser.new_page(viewport=dict(width=393,height=852),is_mobile=True,has_touch=True)
    page.add_init_script("""window.GardenAndroid={request(id,op,body){
        let result={},args=JSON.parse(body)
        if(op==='init') result=JSON.parse(localStorage.getItem('mock')||'{}')
        if(op==='settings') result.ready=Boolean(args.key)
        if(op==='chat'){
          window.lastRequest=args
          result.reply='测试回复'
        }
        if(op==='write') localStorage.setItem('mock',body)
        setTimeout(()=>window.gardenResult(id,result),5)
    }}""")
    page.goto((Path(tmp)/'assets/index.html').as_uri())
    expect(page.locator('#hunger b')).to_have_text('55')
    page.locator('[data-act=feed]').tap()
    expect(page.locator('#hunger b')).to_have_text('80')
    page.locator('#settings').tap()
    assert page.locator('#model').input_value()=='deepseek-flash'
    assert page.locator('#endpoint').input_value()=='https://api.deepseek.com'
    page.locator('#thinking').check()
    page.locator('#key').fill('offline-test-key')
    page.locator('#options .primary').tap()
    page.wait_for_selector('#prefs',state='hidden')
    for text in ['我叫小白','我叫小黑','不要改成小黑','记住我喜欢草莓','在吗']:
        page.locator('#text').fill(text)
        page.locator('#go').tap()
        page.wait_for_selector('#go:enabled')
    req=page.evaluate("window.lastRequest")
    assert req['thinking'] and req['messages'][-1]=={'role':'user','content':'在吗'}
    assert '小白' in req['messages'][0]['content'] and '草莓' in req['messages'][0]['content']
    assert sum(x['content']=='在吗' for x in req['messages'])==1
    assert 'offline-test-key' not in page.evaluate("localStorage.getItem('mock')")
    page.reload()
    expect(page.locator('#hunger b')).to_have_text('80')
    page.locator('#history').tap()
    assert '测试回复' in page.locator('#log').inner_text()
    print('PASS: APK assets, phone UI, touch, name refusal, memory, mock chat payload, persistence')
    page.add_init_script("window.PetOverlay={surface:(op,v)=>window.cmd=[op,v]}")
    page.set_viewport_size(dict(width=168,height=202))
    page.reload()
    page.wait_for_selector("body[data-view=pet]")
    page.wait_for_timeout(450)
    page.locator('#pet').tap()
    page.wait_for_timeout(350)
    assert page.evaluate("life().patCount")>0
    page.wait_for_selector('#pet:enabled')
    page.evaluate("changeView('menu')")
    page.set_viewport_size(dict(width=316,height=320))
    page.locator('[data-command=chat]').tap()
    assert page.evaluate("cmd")==['open','chat']
    print("PASS: overlay view, touch pat, menu and chat dispatch")
    browser.close()
