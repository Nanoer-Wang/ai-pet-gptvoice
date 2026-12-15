"""Windows garden. Only bundled UI files are served by WebView2."""
import json
import os
import sys
import threading
from pathlib import Path
from urllib.parse import urlparse

from src.config import config
from src.companion import check_life, edit_memory, export_pet, import_pet, stamp
from src.relay import Pairing, local_addresses
from src.perch import Perch
from src.pet_graph import PetBrain
from src.voice import VoiceService
from src.voice_profile import update_env


class Garden:
    def __init__(self):
        self._brain = PetBrain()
        if not self._brain.state.name:
            self._brain.state.name = '芽芽'
        self._brain.set_reasoning_mode(os.getenv("DEEPSEEK_THINKING") == "enabled")
        self._sound = os.getenv("PET_READ_ALOUD") == "1"
        self._window = None
        self._classic = False
        self._perch = None
        self._pair = None
        self._lock = threading.RLock()
        self._voice = VoiceService(self._heard, lambda msg: self._event("status", msg), self._voice_state)
        self._heard_text = ""

    def _event(self, key, value):
        if self._window:
            self._window.evaluate_js("window.gardenEvent(%s,%s)" % (json.dumps(key), json.dumps(value)))

    def _voice_state(self, running):
        if not running:
            self._event("voice", self._heard_text)
            self._heard_text = ""

    def _heard(self, text):
        if self._voice.running:
            self._heard_text = text
            self._voice.stop()

    def voice(self, op, args):
        if op == "listen":
            self._voice.start()
        elif op == "stop":
            self._voice.stop()
        elif op == "speak" and self._sound:
            self._voice.speak(args["text"])
        return {}

    def advanced(self):
        self._classic = True
        self._window.destroy()

    def surface(self, op, value=None):
        if self._perch:
            return self._perch.command(op,value)

    def pairing(self, op, address=""):
        if op == "stop" and self._pair:
            self._pair.close()
            self._pair = None
        if op == "open":
            if address not in local_addresses():
                return {"error":"请选择电脑的 Wi-Fi 地址"}
            if self._pair:
                self._pair.close()
            try:
                self._pair = Pairing(address, self._exchange)
            except OSError:
                return {"error":"无法监听，请检查地址和端口 38571"}
        if self._pair and self._pair.active:
            return {"address":self._pair.server_address[0],"code":self._pair.code}
        return {"addresses":local_addresses()}

    def _exchange(self, request):
        with self._lock:
            brain = self._brain
            revision = brain.state.revision
            if request["op"] == "pull":
                return {"rev":revision, "pet":export_pet(brain)}
            if request["op"] == "push" and request.get("expected") == revision:
                import_pet(brain,request["pet"])
                if self._window:
                    self._event("synced", True)
                return {"rev":brain.state.revision, "ok":True}
            extended = (len(brain.store.get_chat_history(31)) > 30 or
                        sum(m.category != "profile" for m in brain.store.get_important_memories(-1)) > 80)
            return {"rev":revision,"extended":extended}

    def _snapshot(self):
        s = self._brain.state
        return dict(name=s.display_name, owner=s.owner_name, energy=s.energy, hunger=s.hunger,
                    happiness=s.happiness, level=s.level, experience=s.experience, bond=s.intimacy,
                    history=s.conversation_history, life=s.life, rev=s.revision, trust=s.trust,
                    memories=[m.content for m in self._brain.store.get_important_memories(-1) if m.category!="profile"][:80],
                    ready=config.llm.is_valid, model=config.llm.model_name, endpoint=config.llm.api_base,
                    sound=self._sound, still=os.getenv("PET_STILL") == "1", thinking=self._brain.reasoning_mode)

    def _settings(self, args):
        endpoint = args["endpoint"].strip().rstrip("/")
        url = urlparse(endpoint)
        if (not url.hostname or url.username or url.query or url.fragment or
                not (url.scheme == "https" or (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1"}))):
            raise ValueError("请填写有效的 API 基础地址")
        if config.llm.is_valid and endpoint != config.llm.api_base and not (args["key"] or args["forget"]):
            raise ValueError("更换端点请重新填写密钥")
        values = dict(OPENAI_API_BASE=endpoint, LLM_MODEL_NAME=args["model"],
                      DEEPSEEK_THINKING="enabled" if args["thinking"] else "disabled",
                      PET_STILL=str(int(args["still"])), PET_NAME=args["name"])
        if args["forget"] or args["key"]:
            values["OPENAI_API_KEY"] = "" if args["forget"] else args["key"]
        self._brain.set_profile(args["name"], args["owner"])
        update_env(values)
        config.reload()
        self._brain.set_reasoning_mode(args["thinking"])

    def request(self, op, args):
        with self._lock:
            try:
                return self._request(op, args)
            except Exception as exc:
                code = getattr(exc, "status_code", None)
                return {"error": {401: "密钥无效，请检查 AI 设置。", 402: "模型账户余额不足。",
                                  429: "请求过快，请稍后重试。"}.get(code, "操作失败，请检查网络、配置或存档权限。")}

    def _request(self, op, args):
        brain = self._brain
        brain.tick()
        reply = ""
        if op == "init":
            if self._perch:
                self._perch.attach()
        elif op == "memory":
            if not edit_memory(brain,args):
                return {"error":"这条记忆已更新或需要在设置中改名"}
        elif op == "life":
            if args.get("rev",brain.state.revision) != brain.state.revision:
                return self._snapshot()
            brain.state.life = check_life(args["life"])
        elif op == "settings":
            self._settings(args)
        elif op == "sound":
            self._sound = bool(args["enabled"])
            update_env({"PET_READ_ALOUD": str(int(self._sound))})
        elif op == "action":
            {"feed": brain.feed, "play": brain.play, "pat": brain.pet,
             "dance": brain.play, "sleep": brain.sleep}[args["action"]]()
        elif op == "chat":
            reply = brain.chat(args["text"])
        elif op == "clear":
            brain.clear_history()
        elif op == "tick":
            brain.save()
        if op in {"action","chat","settings","clear","life"}:
            if op != "life" or args.get("meaningful",True):
                stamp(brain.state)
            brain.save()
        return {**self._snapshot(), "reply":reply}

    def _shutdown(self):
        self._window = None
        if self._pair:
            self._pair.close()
        if self._voice.running:
            self._voice.stop()
        if self._lock.acquire(blocking=False):
            try:
                self._brain.save()
            finally:
                self._lock.release()


def main(smoke=False):
    if "--classic" in sys.argv or sys.platform != "win32":
        from src.main import main as classic
        classic()
        return
    # DirectComposition surfaces can ignore the top-level window's region.
    flags = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (flags + " --disable-gpu --disable-direct-composition").strip()
    import webview
    api = Garden()
    page = Path(__file__).resolve().parent / "garden" / "index.html"
    api._window = webview.create_window("芽芽 · 桌面伙伴", str(page), js_api=api,
        width=224, height=231, min_size=(65,65), hidden=True, frameless=True,
        easy_drag=False, resizable=False, shadow=False, background_color="#141c27", on_top=True)
    api._perch = Perch(api._window, smoke)
    window = api._window
    window.events.closed += api._shutdown
    if smoke:
        import time
        verified = threading.Event()

        def verify():
            try:
                for _ in range(100):
                    if window.evaluate_js("document.querySelector('#hunger b')?.innerText") == '55':
                        break
                    time.sleep(.1)
                if not api._perch.shape or not window.evaluate_js("document.body.dataset.view === 'pet'"):
                    return
                window.evaluate_js("window.changeView('menu')")
                time.sleep(.35)
                window.evaluate_js("document.querySelector('[data-command=feed]').click()")
                for _ in range(80):
                    if window.evaluate_js("document.querySelector('#hunger b').innerText") == '80':
                        break
                    time.sleep(.1)
                if api._brain.state.hunger != 80:
                    return
                window.evaluate_js("document.querySelector('#text').value='你好';document.querySelector('#go').click()")
                for _ in range(80):
                    if '贴贴' in window.evaluate_js("document.querySelector('#log').innerText"):
                        verified.set()
                        return
                    time.sleep(.1)
            finally:
                window.destroy()

        webview.start(verify, gui="edgechromium", private_mode=True)
        if not verified.is_set():
            raise SystemExit(2)
        return
    def ready():
        window.events.loaded.wait()
        window.show()
    webview.start(ready, gui="edgechromium", private_mode=True)
    if api._classic:
        from src.ui import PetApp
        PetApp().mainloop()
