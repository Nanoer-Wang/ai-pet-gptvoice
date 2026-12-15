"""Run a fresh EXE against a solid backplate and verify real mouse hits."""
import os, sys, time, tempfile, shutil, sqlite3, json, subprocess, ctypes as c
from pathlib import Path
if __name__ != '__main__' or sys.argv[1:] != ['--exercise-mouse']:
    raise SystemExit('Windows integration check uses real mouse input. Run with --exercise-mouse.')
import win32gui as g, win32con as wc, win32api as a, win32process as wp
u=c.windll.user32
u.SetThreadDpiAwarenessContext(c.c_void_p(-4))
root=Path(__file__).resolve().parent
src=root.parent/'dist/AI宠物.exe'
def wait(duration):
    until=time.monotonic()+duration
    while time.monotonic()<until:
        g.PumpWaitingMessages()
        time.sleep(.015)
def hit(xy):return u.GetAncestor(g.WindowFromPoint(xy),2)
def pix(xy):
    dc=g.GetDC(0)
    color=g.GetPixel(dc,*xy)
    g.ReleaseDC(0,dc)
    return color
def verify_image(hwnd):
    _,pid=wp.GetWindowThreadProcessId(hwnd)
    h=a.OpenProcess(0x1000,False,pid)
    try:
        buf=c.create_unicode_buffer(2048)
        size=c.c_uint(len(buf))
        return c.windll.kernel32.QueryFullProcessImageNameW(int(h),0,buf,c.byref(size)) and Path(buf.value)==exe
    finally:h.Close()
def start():
    found=[]
    def find(h,unused):
        if g.IsWindowVisible(h) and g.GetWindowText(h)=='芽芽 · 桌面伙伴' and verify_image(h):found.append(h)
    for i in range(800):
        wait(.13)
        g.EnumWindows(find,0)
        if found:return found[0]
        assert proc.poll() is None,proc.returncode
    raise TimeoutError('No visible pet')
def position(x,y):
    l,t,r,b=g.GetWindowRect(hwnd)
    return (l+round((r-l)*x),t+round((b-t)*y))
def point(x,y):
    xy=position(x,y)
    assert hit(xy)==hwnd and verify_image(hwnd),(x,y,xy,hit(xy),hwnd)
    a.SetCursorPos(xy)
    wait(.12)
    assert a.GetCursorPos()==xy and hit(xy)==hwnd
    return xy
def click(x,y,right=False):
    point(x,y)
    a.mouse_event(8 if right else 2,0,0)
    wait(.08)
    a.mouse_event(16 if right else 4,0,0)
    wait(.65)
def check_surface(name):
    x,y,r,b=g.GetWindowRect(hwnd)
    size=(r-x,b-y)
    print('test',hwnd,board,'rect',g.GetWindowRect(hwnd),g.GetWindowRect(board),'hits',hit((x+4,y+5)),hit(position(.5,.65)),hex(pix((x+4,y+5))),hex(pix((x-20,y+5))),flush=True)
    assert hit((x+4,y+5))==board and hit(position(.5,.65))==hwnd
    assert pix((x+4,y+5))==pix((x-20,y+5))==0xffffff
    print(name,size,'transparent + hit OK',flush=True)
with tempfile.TemporaryDirectory(prefix='perch-qa-') as temp:
    exe=Path(temp)/src.name
    shutil.copyfile(src,exe)
    data=Path(temp)/'data'
    data.mkdir()
    env={k:v for k,v in os.environ.items() if not k.startswith(('OPENAI_', 'PET_', 'LANGCHAIN_', 'LANGSMITH_', 'DEEPSEEK_'))}
    env.update(PET_DATA_DIR=str(data),OPENAI_API_KEY='sk-xxx')
    for opt in ['button','menu']:
        proc=subprocess.Popen([str(exe)],cwd=temp,env=env)
        hwnd=start()
        wait(2.3)
        l,t,r,b=g.GetWindowRect(hwnd)
        board=g.CreateWindowEx(wc.WS_EX_TOPMOST|wc.WS_EX_TOOLWINDOW,'STATIC','',wc.WS_POPUP|wc.SS_WHITERECT|wc.SS_NOTIFY,r-740,b-630,900,630,0,0,0,None)
        g.SetWindowPos(board,hwnd,r-740,b-630,900,630,wc.SWP_SHOWWINDOW|wc.SWP_NOACTIVATE)
        g.UpdateWindow(board)
        original=a.GetCursorPos()
        try:
            wait(.75)
            check_surface('exe-pet')
            if opt=='button':
                click(.5,.65)
                x,y=point(.5,.65)
                a.mouse_event(2,0,0)
                try:
                    for i in range(1,20):
                        a.SetCursorPos((x-8*i,y-7*i))
                        wait(.035)
                finally:a.mouse_event(4,0,0)
                wait(.4)
                x1,y1,_,_=g.GetWindowRect(hwnd)
                print('drag',x1-l,y1-t,flush=True)
                assert x1<l-100 and y1<t-90
                click(.5,.65,True)
                check_surface('exe-menu')
                click(.27,.23)
                wait(.6)
                assert g.GetWindowRect(hwnd)[2]-g.GetWindowRect(hwnd)[0]==r-l
                click(.897,.35)
            else:
                click(.5,.65,True)
                check_surface('exe-menu')
                click(.88,.12)
            for i in range(150):
                if not g.IsWindow(hwnd):break
                wait(.1)
            assert not g.IsWindow(hwnd),'quit failed'
        finally:
            a.SetCursorPos(original)
            g.DestroyWindow(board)
            if g.IsWindow(hwnd) and verify_image(hwnd):g.PostMessage(hwnd,wc.WM_CLOSE,0,0)
            proc.wait(60)
        assert proc.returncode==0,proc.returncode
        db=next(Path(temp).rglob('pet_data.db'))
        conn=sqlite3.connect(db)
        state=json.loads(conn.execute("select state_json from pet_state").fetchone()[0])
        conn.close()
        print('exit',opt,'OK','saved',state.get('hunger'),state.get('life',{}).get('patCount'),flush=True)
        assert 79<=round(state['hunger'])<=80 and state['life']['patCount']==1
    print('PASS')
