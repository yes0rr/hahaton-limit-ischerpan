"""Локальное распознавание речи на бэкенде через faster-whisper (CPU, int8).

Используется как резервный и основной (для Яндекс Браузера, Firefox, Safari)
способ голосового ввода, когда браузерный Web Speech API недоступен.
"""

from __future__ import annotations

import importlib.util
import io
import logging

logger = logging.getLogger(__name__)
import os
import threading
import time
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent

ALLOWED_MODELS = ("tiny", "base", "small", "medium")
ALLOWED_DEVICES = ("cpu", "cuda", "auto")

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 МБ
MAX_AUDIO_DURATION_SEC = 65.0  # ~60 сек + запас на контейнер
TARGET_SAMPLE_RATE = 16000

INSTALL_HINT = "Серверное распознавание не установлено: pip install faster-whisper"


class VoiceError(Exception):
    """Базовая ошибка модуля распознавания речи."""


class VoiceUnavailableError(VoiceError):
    """faster-whisper не установлен или модель недоступна (HTTP 503)."""


class VoiceBadAudioError(VoiceError):
    """Некорректное, пустое или слишком длинное аудио (HTTP 400)."""


class VoiceTooLargeError(VoiceError):
    """Размер аудиофайла превышает лимит (HTTP 413)."""


_MODEL_LOCK = threading.Lock()
_TRANSCRIBE_LOCK = threading.Lock()
_MODEL_INSTANCE: Any = None
_MODEL_KEY: tuple | None = None
_MODEL_LOADING = False
_MODEL_ERROR: str | None = None
_PRELOAD_STARTED = False


def load_voice_config() -> dict[str, Any]:
    """Читает настройки голосового распознавания из окружения и .env."""
    env_path = ROOT_DIR / ".env"
    raw = {
        "VOICE_MODEL": os.environ.get("VOICE_MODEL", ""),
        "VOICE_DEVICE": os.environ.get("VOICE_DEVICE", ""),
        "VOICE_COMPUTE_TYPE": os.environ.get("VOICE_COMPUTE_TYPE", ""),
        "VOICE_PRELOAD": os.environ.get("VOICE_PRELOAD", ""),
        "VOICE_CPU_THREADS": os.environ.get("VOICE_CPU_THREADS", ""),
    }
    if env_path.exists():
        try:
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k in raw and not raw[k]:
                    raw[k] = v
        except OSError:
            pass

    model = (raw["VOICE_MODEL"] or "small").strip().lower()
    if model not in ALLOWED_MODELS:
        model = "small"

    device = (raw["VOICE_DEVICE"] or "cpu").strip().lower()
    if device not in ALLOWED_DEVICES:
        device = "cpu"

    compute_type = (
        (raw["VOICE_COMPUTE_TYPE"] or ("int8" if device == "cpu" else "float16"))
        .strip()
        .lower()
    )

    preload_str = (raw["VOICE_PRELOAD"] or "1").strip().lower()
    preload = preload_str not in ("0", "false", "no", "off")

    default_threads = os.cpu_count() or 4
    try:
        cpu_threads = (
            int(raw["VOICE_CPU_THREADS"])
            if raw["VOICE_CPU_THREADS"]
            else default_threads
        )
        if cpu_threads < 1:
            cpu_threads = default_threads
    except ValueError:
        cpu_threads = default_threads

    return {
        "model": model,
        "device": device,
        "compute_type": compute_type,
        "preload": preload,
        "cpu_threads": cpu_threads,
    }


def is_library_installed() -> bool:
    """Проверяет, установлены ли faster_whisper, av и numpy без тяжёлого импорта."""
    return (
        importlib.util.find_spec("faster_whisper") is not None
        and importlib.util.find_spec("av") is not None
        and importlib.util.find_spec("numpy") is not None
    )


def get_voice_status() -> dict[str, Any]:
    """Возвращает статус серверного распознавания для GET /api/voice/status."""
    cfg = load_voice_config()
    installed = is_library_installed()
    return {
        "available": installed,
        "loaded": _MODEL_INSTANCE is not None,
        "loading": _MODEL_LOADING,
        "model": cfg["model"],
        "device": cfg["device"],
        "compute_type": cfg["compute_type"],
        "preload": cfg["preload"],
        "max_bytes": MAX_AUDIO_BYTES,
        "max_duration_sec": 60,
        "error": None
        if installed
        else INSTALL_HINT
        if _MODEL_ERROR is None
        else _MODEL_ERROR,
    }


def _get_or_load_model() -> tuple[Any, dict[str, Any]]:
    """Лениво загружает и кеширует модель faster-whisper (потокобезопасно)."""
    global _MODEL_INSTANCE, _MODEL_KEY, _MODEL_LOADING, _MODEL_ERROR

    if not is_library_installed():
        raise VoiceUnavailableError(INSTALL_HINT)

    cfg = load_voice_config()
    key = (cfg["model"], cfg["device"], cfg["compute_type"], cfg["cpu_threads"])

    if _MODEL_INSTANCE is not None and key == _MODEL_KEY:
        return _MODEL_INSTANCE, cfg

    with _MODEL_LOCK:
        if _MODEL_INSTANCE is not None and key == _MODEL_KEY:
            return _MODEL_INSTANCE, cfg

        _MODEL_LOADING = True
        _MODEL_ERROR = None
        try:
            from faster_whisper import WhisperModel  # type: ignore

            model = WhisperModel(
                cfg["model"],
                device=cfg["device"],
                compute_type=cfg["compute_type"],
                cpu_threads=cfg["cpu_threads"],
            )
            _MODEL_INSTANCE = model
            _MODEL_KEY = key
            return _MODEL_INSTANCE, cfg
        except Exception as exc:
            _MODEL_ERROR = (
                f"Не удалось загрузить модель Whisper ({cfg['model']}): {exc}"
            )
            raise VoiceUnavailableError(_MODEL_ERROR) from exc
        finally:
            _MODEL_LOADING = False


def preload_model_async() -> None:
    """Прогревает модель в фоновом потоке при старте сервера, если VOICE_PRELOAD=1."""
    global _PRELOAD_STARTED
    cfg = load_voice_config()
    if not cfg["preload"] or not is_library_installed():
        return
    if _PRELOAD_STARTED:
        return
    _PRELOAD_STARTED = True

    def _worker() -> None:
        t0 = time.perf_counter()
        try:
            _get_or_load_model()
            dt = time.perf_counter() - t0
            print(
                f"[voice] Модель Whisper '{cfg['model']}' ({cfg['device']}/{cfg['compute_type']}) прогрета за {dt:.2f} с",
                flush=True,
            )
        except Exception as exc:
            logger.warning("[voice] Прогрев Whisper пропущен: %s", exc)

    threading.Thread(target=_worker, name="whisper-preload", daemon=True).start()


def _decode_audio_bytes(raw_bytes: bytes, sample_rate: int = TARGET_SAMPLE_RATE):
    """Декодирует webm/ogg/mp4/wav/mp3 в mono float32 16kHz через PyAV.

    Собственный декодер совместим и со старыми, и с новыми версиями PyAV (в т.ч. av>=17,
    где убрали аргумент metadata_errors в av.open).
    """
    import av  # type: ignore
    import numpy as np  # type: ignore

    resampler = av.audio.resampler.AudioResampler(
        format="s16",
        layout="mono",
        rate=sample_rate,
    )
    chunks = []
    try:
        with av.open(io.BytesIO(raw_bytes), mode="r") as container:
            if not container.streams.audio:
                raise VoiceBadAudioError("В файле не найдена аудиодорожка.")
            for frame in container.decode(audio=0):
                for rf in resampler.resample(frame):
                    chunks.append(rf.to_ndarray().reshape(-1))
            for rf in resampler.resample(None):
                chunks.append(rf.to_ndarray().reshape(-1))
    except VoiceBadAudioError:
        raise
    except Exception as exc:
        raise VoiceBadAudioError(f"Не удалось прочитать аудиофайл: {exc}") from exc

    if not chunks:
        raise VoiceBadAudioError("Аудио не содержит звука.")

    pcm = np.concatenate(chunks)
    if pcm.size == 0:
        raise VoiceBadAudioError("Аудио не содержит звука.")

    duration_sec = pcm.size / float(sample_rate)
    if duration_sec > MAX_AUDIO_DURATION_SEC:
        raise VoiceBadAudioError("Запись слишком длинная (максимум 60 секунд).")

    return pcm.astype(np.float32) / 32768.0, duration_sec


def transcribe_audio(
    raw_bytes: bytes,
    content_type: str = "",
    language: str = "ru",
) -> dict[str, Any]:
    """Распознаёт переданное аудио и возвращает словарь с текстом и метриками."""
    if not raw_bytes:
        raise VoiceBadAudioError("Пустой аудиофайл.")
    if len(raw_bytes) > MAX_AUDIO_BYTES:
        raise VoiceTooLargeError("Аудиофайл слишком большой (максимум 10 МБ).")

    if not is_library_installed():
        raise VoiceUnavailableError(INSTALL_HINT)

    t0 = time.perf_counter()
    audio, duration_sec = _decode_audio_bytes(raw_bytes)
    model, cfg = _get_or_load_model()

    lang = (language or "ru").strip().lower()[:8] or "ru"
    with _TRANSCRIBE_LOCK:
        segments, _info = model.transcribe(
            audio,
            language=lang,
            beam_size=1,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 400},
            without_timestamps=False,
            condition_on_previous_text=False,
        )
        parts = [seg.text.strip() for seg in segments if seg.text and seg.text.strip()]

    text = " ".join(parts).strip()
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "text": text,
        "language": lang,
        "duration_sec": round(duration_sec, 2),
        "elapsed_ms": elapsed_ms,
        "model": cfg["model"],
    }
