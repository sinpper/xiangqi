"""轻量音效：首次运行时合成 WAV，再用 QSoundEffect 播放。"""
from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path
from typing import Dict

from PyQt5.QtCore import QUrl
from PyQt5.QtMultimedia import QSoundEffect

from ..config import game_root

SAMPLE_RATE = 22050
SOUND_NAMES = ("move", "capture", "check", "win", "lose", "select")


def _write_wav(path: Path, samples) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(SAMPLE_RATE)
        frames = bytearray()
        for value in samples:
            value = max(-1.0, min(1.0, value))
            frames += struct.pack("<h", int(value * 32767))
        fh.writeframes(bytes(frames))


def _tone(freq: float, duration: float, volume: float, decay: float = 9.0) -> list:
    count = int(SAMPLE_RATE * duration)
    result = []
    for i in range(count):
        t = i / SAMPLE_RATE
        env = min(1.0, i / max(1, int(SAMPLE_RATE * 0.004))) * math.exp(-decay * t)
        result.append(math.sin(2 * math.pi * freq * t) * volume * env)
    return result


def _mix(a: list, b: list, offset: int = 0) -> list:
    size = max(len(a), len(b) + offset)
    result = [0.0] * size
    for i, value in enumerate(a):
        result[i] += value
    for i, value in enumerate(b):
        result[i + offset] += value
    return result


def _noise(duration: float, volume: float, decay: float = 35.0, seed: int = 3) -> list:
    rng = random.Random(seed)
    count = int(SAMPLE_RATE * duration)
    result = []
    for i in range(count):
        t = i / SAMPLE_RATE
        env = math.exp(-decay * t)
        result.append((rng.random() * 2 - 1) * volume * env)
    return result


def _build(name: str) -> list:
    if name == "move":
        return _mix(_noise(0.055, 0.30, 42, 11), _tone(190, 0.065, 0.22, 35))
    if name == "capture":
        return _mix(_noise(0.11, 0.46, 28, 17), _tone(92, 0.16, 0.42, 18))
    if name == "check":
        one = _tone(740, 0.085, 0.30, 18)
        two = _tone(988, 0.11, 0.28, 16)
        return _mix(one, two, int(SAMPLE_RATE * 0.09))
    if name == "win":
        result = []
        for freq in (523.25, 659.25, 783.99, 1046.5):
            result = _mix(result, _tone(freq, 0.16, 0.25, 8), int(SAMPLE_RATE * 0.09))
        return result
    if name == "lose":
        result = []
        for freq in (392.0, 329.63, 261.63):
            result = _mix(result, _tone(freq, 0.22, 0.24, 7), int(SAMPLE_RATE * 0.13))
        return result
    return _tone(520, 0.04, 0.12, 40)


class SoundPlayer:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._effects: Dict[str, QSoundEffect] = {}
        self._ready = False
        if enabled:
            self.ensure_ready()

    def ensure_ready(self) -> bool:
        if self._ready:
            return True
        try:
            folder = game_root() / "assets" / "sounds"
            folder.mkdir(parents=True, exist_ok=True)
            for name in SOUND_NAMES:
                path = folder / f"{name}.wav"
                if not path.exists() or path.stat().st_size < 512:
                    _write_wav(path, _build(name))
                effect = QSoundEffect()
                effect.setSource(QUrl.fromLocalFile(str(path)))
                effect.setVolume(0.36 if name in ("move", "select") else 0.48)
                self._effects[name] = effect
            self._ready = True
            return True
        except Exception:
            self._ready = False
            return False

    def set_enabled(self, enabled: bool):
        self.enabled = bool(enabled)
        if self.enabled:
            self.ensure_ready()

    def play(self, name: str):
        if not self.enabled:
            return
        if not self._ready and not self.ensure_ready():
            return
        effect = self._effects.get(name)
        if effect is not None:
            try:
                effect.play()
            except Exception:
                pass
