from __future__ import annotations

import asyncio
import importlib.util
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable


class VoiceService:
    """连续多轮语音交互服务。

    点击开始后：循环监听 -> 识别 -> 交给宠物回复 -> TTS 播放。
    宠物回复/播放期间会暂停监听，避免把宠物自己的声音再次识别进去。
    """

    def __init__(
        self,
        on_text: Callable[[str], None],
        on_status: Callable[[str], None] | None = None,
        on_state_change: Callable[[bool], None] | None = None,
    ):
        self.on_text = on_text
        self.on_status = on_status or (lambda text: None)
        self.on_state_change = on_state_change or (lambda running: None)
        self._running = False
        self._paused = False
        self._session = 0
        self._audio_epoch = 0
        self._playing = False
        self._thread: threading.Thread | None = None
        self._tts_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._whisper_model = None

    @property
    def running(self) -> bool:
        with self._state_lock:
            return self._running

    @property
    def paused(self) -> bool:
        with self._state_lock:
            return self._paused or self._playing

    def start(self) -> bool:
        with self._state_lock:
            if self._running:
                return True
            self._session += 1
            session = self._session
            self._running = True
            self._paused = False
        self.on_state_change(True)
        self._thread = threading.Thread(target=self._listen_loop, args=(session,), daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        changed = False
        with self._state_lock:
            if self._running:
                changed = True
            self._session += 1
            self._running = False
            self._paused = False
        if changed:
            self.on_state_change(False)
        self.on_status("语音交互已结束")

    def pause(self) -> None:
        with self._state_lock:
            if self._running:
                self._paused = True

    def resume(self) -> None:
        with self._state_lock:
            if self._running:
                self._paused = False
        if self.running:
            self.on_status("语音交互中：请直接说话")

    def speak(self, text: str, on_done: Callable[[], None] | None = None, cute: bool = True) -> None:
        threading.Thread(target=self._speak_sync, args=(text, on_done, cute), daemon=True).start()

    def _listen_loop(self, session=None) -> None:
        if session is None:
            session = self._session
        try:
            self._listen(session)
        except Exception as exc:
            if session == self._session:
                self.stop()
                self.on_status(f"语音初始化失败：{type(exc).__name__}")

    def _listen(self, session) -> None:
        try:
            import speech_recognition as sr
        except Exception as exc:
            self.on_status(f"语音识别不可用：请先安装 SpeechRecognition / PyAudio（{type(exc).__name__}）")
            if session == self._session:
                self.stop()
            return

        recognizer = sr.Recognizer()
        recognizer.dynamic_energy_threshold = True
        recognizer.dynamic_energy_adjustment_damping = float(os.getenv("VOICE_ENERGY_DAMPING", "0.15"))
        recognizer.dynamic_energy_ratio = float(os.getenv("VOICE_ENERGY_RATIO", "1.45"))
        recognizer.pause_threshold = float(os.getenv("VOICE_PAUSE_THRESHOLD", "0.55"))
        recognizer.non_speaking_duration = float(os.getenv("VOICE_NON_SPEAKING_DURATION", "0.25"))
        if os.getenv("VOICE_ENERGY_THRESHOLD"):
            recognizer.energy_threshold = int(os.getenv("VOICE_ENERGY_THRESHOLD", "300"))

        try:
            mic_index_env = os.getenv("VOICE_MIC_INDEX", "").strip()
            microphone = sr.Microphone(device_index=int(mic_index_env)) if mic_index_env else sr.Microphone()
        except Exception as exc:
            self.on_status(f"没有检测到可用麦克风或 PyAudio 未正确安装：{type(exc).__name__}")
            if session == self._session:
                self.stop()
            return

        try:
            with microphone as source:
                self.on_status("正在校准麦克风噪声，请保持安静…")
                recognizer.adjust_for_ambient_noise(source, duration=float(os.getenv("VOICE_CALIBRATE_SECONDS", "1.2")))
        except Exception as exc:
            self.on_status(f"麦克风初始化失败：{type(exc).__name__}")
            if session == self._session:
                self.stop()
            return

        timeout = float(os.getenv("VOICE_LISTEN_TIMEOUT", "6"))
        phrase_time_limit = float(os.getenv("VOICE_PHRASE_TIME_LIMIT", "9"))
        self.on_status("语音交互中：请直接说话")
        while self.running and session == self._session:
            epoch = self._audio_epoch
            if self.paused:
                time.sleep(0.08)
                continue

            try:
                with microphone as source:
                    self.on_status("正在听你说话…")
                    audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)

                if self.paused or not self.running or session != self._session or epoch != self._audio_epoch:
                    continue

                engine_name = os.getenv("VOICE_STT_ENGINE", "auto").strip().lower()
                if engine_name in {"auto", "whisper", "faster_whisper"}:
                    self.on_status("正在识别语音…本地 Whisper 首次可能较慢")
                else:
                    self.on_status("正在识别语音…")
                text = self._recognize(recognizer, audio, sr).strip()
                if self.paused or not self.running or session != self._session or epoch != self._audio_epoch:
                    continue
                if self._is_noise_text(text):
                    self.on_status("听到了声音，但不像一句有效的话")
                    continue
                if text:
                    self.pause()
                    self.on_status(f"识别到：{text}")
                    self.on_text(text)
            except sr.WaitTimeoutError:
                continue
            except sr.UnknownValueError:
                self.on_status("没听清，请再说一次")
            except Exception as exc:
                self.on_status(f"语音识别出错：{type(exc).__name__}")
                time.sleep(0.8)

    def _recognize(self, recognizer, audio, sr_module) -> str:
        engine = os.getenv("VOICE_STT_ENGINE", "auto").lower().strip()
        language = os.getenv("VOICE_LANGUAGE", "zh-CN")

        if engine in {"auto", "whisper", "faster_whisper"}:
            if importlib.util.find_spec("faster_whisper") is not None:
                return self._recognize_faster_whisper(audio, language)
            if engine in {"whisper", "faster_whisper"}:
                raise ImportError("未安装 faster-whisper，请执行：pip install faster-whisper")

        if engine == "sphinx":
            # 需要额外安装 pocketsphinx；中文模型需用户自行配置。
            return recognizer.recognize_sphinx(audio, language=language)

        return self._recognize_google_best_effort(recognizer, audio, language)

    def _recognize_google_best_effort(self, recognizer, audio, language: str) -> str:
        result = recognizer.recognize_google(audio, language=language, show_all=True)
        if isinstance(result, dict):
            alternatives = result.get("alternative") or []
            if alternatives:
                best = max(alternatives, key=lambda item: item.get("confidence", 0.0))
                return str(best.get("transcript", ""))
        if isinstance(result, list) and result:
            first = result[0]
            if isinstance(first, dict):
                return str(first.get("transcript", ""))
        if isinstance(result, str):
            return result
        raise ValueError("Google Web Speech 没有返回有效候选")

    def _recognize_faster_whisper(self, audio, language: str) -> str:
        from faster_whisper import WhisperModel

        model_size = os.getenv("VOICE_WHISPER_MODEL", "small")
        device = os.getenv("VOICE_WHISPER_DEVICE", "cpu")
        compute_type = os.getenv("VOICE_WHISPER_COMPUTE_TYPE", "int8")
        lang = (language or "zh-CN").split("-")[0].lower()

        if self._whisper_model is None:
            self._whisper_model = WhisperModel(model_size, device=device, compute_type=compute_type)

        wav_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp.write(audio.get_wav_data())
                wav_path = Path(tmp.name)
            segments, _info = self._whisper_model.transcribe(
                str(wav_path),
                language=lang,
                vad_filter=True,
                beam_size=int(os.getenv("VOICE_WHISPER_BEAM_SIZE", "5")),
                condition_on_previous_text=False,
            )
            return "".join(segment.text for segment in segments).strip()
        finally:
            if wav_path and wav_path.exists():
                try:
                    wav_path.unlink()
                except Exception:
                    pass

    @staticmethod
    def _is_noise_text(text: str) -> bool:
        cleaned = text.strip().replace("。", "").replace("，", "").replace(",", "")
        return cleaned in {"", "嗯", "啊", "呃", "额", "嗯嗯", "啊啊", "喂"}

    def _speak_sync(self, text: str, on_done: Callable[[], None] | None = None, cute: bool = True) -> None:
        speech_text = self.clean_text_for_tts(text)
        if not speech_text:
            if on_done:
                on_done()
            return
        with self._tts_lock:
            with self._state_lock:
                self._playing = True
                self._audio_epoch += 1
            try:
                self.on_status("宠物正在说话…")
                engine = os.getenv("VOICE_TTS_ENGINE", "edge").lower().strip()
                if engine in {"gpt_sovits", "gpt-sovits", "sovits"}:
                    self._speak_with_gpt_sovits(speech_text, cute=cute)
                elif engine == "edge":
                    self._speak_with_edge_tts(speech_text, cute=cute)
                else:
                    self._speak_with_pyttsx3(speech_text, cute=cute)
            except Exception as exc:
                # GPT-SoVITS 依赖本地服务；Edge TTS 依赖网络。失败时按顺序兜底，保证宠物不会哑掉。
                self._speak_with_fallbacks(speech_text, cute=cute, original_exc=exc)
            finally:
                with self._state_lock:
                    self._playing = False
                    self._audio_epoch += 1
                if on_done:
                    on_done()

    @staticmethod
    def clean_text_for_tts(text: str) -> str:
        """Convert display text into text that is pleasant to read aloud."""
        cleaned = str(text or "")
        cleaned = re.sub(r"https?://\S+|www\.\S+", " 链接 ", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"```.*?```", " ", cleaned, flags=re.DOTALL)
        cleaned = re.sub(r"`([^`]*)`", r"\1", cleaned)
        cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", cleaned)
        cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
        cleaned = re.sub(r"[\U0001F1E6-\U0001FAFF\U00002700-\U000027BF\U00002600-\U000026FF\ufe0f\u200d]+", " ", cleaned)
        cleaned = re.sub(
            r"(?:(?:[:;=8xX][\-~]?[)(DPpOo/\\])|(?:[（(][^（）()\n]{0,10}(?:笑|哭|泪|捂脸|doge|斜眼|害羞|可爱)[^（）()\n]{0,10}[）)]))",
            " ",
            cleaned,
        )
        cleaned = re.sub(r"[#*_>`~^|{}\[\]<>《》【】「」『』]+", " ", cleaned)
        cleaned = re.sub(r"[()（）]+", " ", cleaned)
        cleaned = re.sub(r"[^\w\s\u4e00-\u9fff，。！？、；：,.!?%℃°+\-]", " ", cleaned)
        cleaned = re.sub(r"([，。！？,.!?])\1+", r"\1", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned.strip()

    def _speak_with_fallbacks(self, text: str, cute: bool = True, original_exc: Exception | None = None) -> None:
        errors: list[str] = []
        if original_exc is not None:
            errors.append(type(original_exc).__name__)

        # 如果主引擎是 GPT-SoVITS，先回退到 Edge TTS；如果 Edge 也失败，再回退系统 TTS。
        engine = os.getenv("VOICE_TTS_ENGINE", "edge").lower().strip()
        if engine not in {"edge", "pyttsx3"}:
            try:
                self.on_status(f"GPT-SoVITS 不可用，回退 Edge TTS：{errors[-1] if errors else ''}")
                self._speak_with_edge_tts(text, cute=cute)
                return
            except Exception as exc:
                errors.append(type(exc).__name__)

        try:
            self.on_status(f"萌系语音不可用，回退系统语音：{' / '.join(errors)}")
            self._speak_with_pyttsx3(text, cute=cute)
        except Exception as fallback_exc:
            self.on_status(f"语音播放出错：{type(fallback_exc).__name__}")

    def _speak_with_gpt_sovits(self, text: str, cute: bool = True) -> None:
        """调用本地 GPT-SoVITS api_v2.py 的 /tts 接口合成并播放语音。

        需要用户先启动 GPT-SoVITS 服务，例如：
        python api_v2.py -a 127.0.0.1 -p 9880 -c GPT_SoVITS/configs/tts_infer.yaml
        """
        if importlib.util.find_spec("requests") is None:
            raise ImportError("requests 未安装，无法调用 GPT-SoVITS API")
        if importlib.util.find_spec("pygame") is None:
            raise ImportError("pygame 未安装，无法播放 GPT-SoVITS 生成的音频")

        import requests

        api_url = self._normalize_gpt_sovits_url(os.getenv("GPT_SOVITS_API", "http://127.0.0.1:9880/tts"))
        ref_audio_path = os.getenv("GPT_SOVITS_REF_AUDIO", "").strip()
        prompt_text = os.getenv("GPT_SOVITS_PROMPT_TEXT", "").strip()
        if not ref_audio_path:
            raise ValueError("尚未设置 GPT_SOVITS_REF_AUDIO，请先在“声音设置”里上传参考音频")
        if not Path(ref_audio_path).exists():
            raise FileNotFoundError(f"GPT-SoVITS 参考音频不存在：{ref_audio_path}")
        if not prompt_text:
            raise ValueError("尚未设置 GPT_SOVITS_PROMPT_TEXT，请填写参考音频实际说的文字")

        payload = {
            "text": text,
            "text_lang": os.getenv("GPT_SOVITS_TEXT_LANG", "zh"),
            "ref_audio_path": ref_audio_path,
            "prompt_text": prompt_text,
            "prompt_lang": os.getenv("GPT_SOVITS_PROMPT_LANG", "zh"),
            "text_split_method": os.getenv("GPT_SOVITS_TEXT_SPLIT_METHOD", "cut5"),
            "batch_size": int(os.getenv("GPT_SOVITS_BATCH_SIZE", "1")),
            "media_type": "wav",
            "streaming_mode": False,
            "speed_factor": float(os.getenv("GPT_SOVITS_SPEED_FACTOR", "1.08" if cute else "1.0")),
            "top_k": int(os.getenv("GPT_SOVITS_TOP_K", "5")),
            "top_p": float(os.getenv("GPT_SOVITS_TOP_P", "1")),
            "temperature": float(os.getenv("GPT_SOVITS_TEMPERATURE", "1")),
            "repetition_penalty": float(os.getenv("GPT_SOVITS_REPETITION_PENALTY", "1.35")),
            "parallel_infer": True,
        }

        wav_path: Path | None = None
        try:
            timeout = float(os.getenv("GPT_SOVITS_TIMEOUT", "60"))
            response = requests.post(api_url, json=payload, timeout=timeout)
            content_type = response.headers.get("content-type", "").lower()
            if response.status_code != 200 or "json" in content_type:
                detail = response.text[:300].replace("\n", " ")
                raise RuntimeError(f"GPT-SoVITS API 返回异常：HTTP {response.status_code} {detail}")

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp.write(response.content)
                wav_path = Path(tmp.name)
            self._play_audio_with_pygame(wav_path)
        finally:
            if wav_path and wav_path.exists():
                try:
                    wav_path.unlink()
                except Exception:
                    pass

    @staticmethod
    def _normalize_gpt_sovits_url(url: str) -> str:
        url = (url or "http://127.0.0.1:9880/tts").strip().rstrip("/")
        if not url.endswith("/tts"):
            url += "/tts"
        return url

    def _speak_with_edge_tts(self, text: str, cute: bool = True) -> None:
        if importlib.util.find_spec("edge_tts") is None:
            raise ImportError("edge-tts 未安装")
        if importlib.util.find_spec("pygame") is None:
            raise ImportError("pygame 未安装，无法播放 edge-tts 生成的音频")

        import edge_tts

        voice = os.getenv("VOICE_EDGE_VOICE", "zh-CN-XiaoxiaoNeural")
        # 通过偏高音高和略快语速做“萌系”效果；不是克隆任何具体角色声音。
        rate = os.getenv("VOICE_EDGE_RATE", "+18%" if cute else "+0%")
        pitch = os.getenv("VOICE_EDGE_PITCH", "+28Hz" if cute else "+0Hz")
        volume = os.getenv("VOICE_EDGE_VOLUME", "+0%")

        mp3_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                mp3_path = Path(tmp.name)

            async def _save() -> None:
                communicate = edge_tts.Communicate(text, voice=voice, rate=rate, pitch=pitch, volume=volume)
                await communicate.save(str(mp3_path))

            asyncio.run(_save())
            self._play_audio_with_pygame(mp3_path)
        finally:
            if mp3_path and mp3_path.exists():
                try:
                    mp3_path.unlink()
                except Exception:
                    pass

    @staticmethod
    def _play_audio_with_pygame(path: Path) -> None:
        import pygame

        pygame.mixer.init()
        try:
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                time.sleep(0.05)
            try:
                pygame.mixer.music.unload()
            except Exception:
                pass
        finally:
            pygame.mixer.quit()

    def _speak_with_pyttsx3(self, text: str, cute: bool = True) -> None:
        import pyttsx3

        engine = pyttsx3.init()
        voices = engine.getProperty("voices") or []
        preferred_keywords = ("xiaoxiao", "xiaoyi", "yaoyao", "huihui", "female", "zh", "chinese")
        for voice in voices:
            info = f"{getattr(voice, 'id', '')} {getattr(voice, 'name', '')}".lower()
            if any(keyword in info for keyword in preferred_keywords):
                engine.setProperty("voice", voice.id)
                break
        rate = int(engine.getProperty("rate") or 180)
        engine.setProperty("rate", min(235, rate + 18) if cute else rate)
        engine.setProperty("volume", float(os.getenv("VOICE_TTS_VOLUME", "1.0")))
        engine.say(text)
        engine.runAndWait()
