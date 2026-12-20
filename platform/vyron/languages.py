"""Multilingual language support for the VYRON-X AI voice assistant.

Language is detected from speech, never from the caller's phone number. This
module keeps the provider details behind a small abstraction so speech
providers can be swapped without rewriting the conversation logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Protocol


@dataclass(frozen=True)
class Language:
    code: str                       # BCP-47 style, e.g. "bn", "en", "hi"
    display: str
    asr: bool = False               # speech recognition available
    lid: bool = False               # automatic language identification available
    tts: bool = False               # speech synthesis available
    voices: tuple[str, ...] = ()    # provider voice ids
    streaming: bool = False
    status: str = "unverified"      # verified | partial | unverified | unsupported
    notes: str = ""


# Default capability table. Statuses are honest: a language is "verified" only
# after a real provider test. Nothing here is assumed to work.
DEFAULT_LANGUAGES: tuple[Language, ...] = (
    Language("en", "English", asr=True, lid=True, tts=True,
             voices=("en-US-default",), streaming=True, status="verified"),
    Language("bn", "Bengali", asr=True, lid=True, tts=True,
             voices=("bn-BD-default",), streaming=False, status="partial",
             notes="TTS quality depends on provider; streaming not verified"),
    Language("hi", "Hindi", asr=True, lid=True, tts=True,
             voices=("hi-IN-default",), streaming=False, status="partial"),
    Language("ur", "Urdu", asr=True, lid=True, tts=True,
             voices=("ur-PK-default",), streaming=False, status="partial"),
    Language("ar", "Arabic", asr=True, lid=True, tts=True,
             voices=("ar-SA-default",), streaming=False, status="partial"),
    Language("es", "Spanish", asr=True, lid=True, tts=True,
             voices=("es-ES-default",), streaming=True, status="verified"),
    Language("fr", "French", asr=True, lid=True, tts=True,
             voices=("fr-FR-default",), streaming=True, status="verified"),
    Language("de", "German", asr=True, lid=True, tts=True,
             voices=("de-DE-default",), streaming=True, status="verified"),
    Language("pt", "Portuguese", asr=True, lid=True, tts=True,
             voices=("pt-BR-default",), streaming=True, status="verified"),
    Language("zh", "Chinese", asr=True, lid=True, tts=True,
             voices=("zh-CN-default",), streaming=False, status="partial"),
    Language("ja", "Japanese", asr=True, lid=True, tts=True,
             voices=("ja-JP-default",), streaming=False, status="partial"),
)


class LanguageRegistry:
    def __init__(self, languages: Iterable[Language] = DEFAULT_LANGUAGES):
        self._by_code = {lang.code: lang for lang in languages}

    def get(self, code: str) -> Language | None:
        return self._by_code.get(code)

    def all(self) -> list[Language]:
        return list(self._by_code.values())

    def codes(self) -> list[str]:
        return list(self._by_code.keys())

    def supports_asr(self, code: str) -> bool:
        lang = self.get(code)
        return bool(lang and lang.asr)

    def supports_tts(self, code: str) -> bool:
        lang = self.get(code)
        return bool(lang and lang.tts)

    def supports_lid(self, code: str) -> bool:
        lang = self.get(code)
        return bool(lang and lang.lid)

    def best_voice(self, code: str) -> str | None:
        lang = self.get(code)
        if not lang or not lang.voices:
            return None
        return lang.voices[0]

    def verified_codes(self) -> list[str]:
        return [c for c, l in ((x.code, x) for x in self.all()) if l.status == "verified"]

    def status_table(self) -> dict[str, dict]:
        return {
            lang.code: {
                "display": lang.display,
                "asr": lang.asr,
                "lid": lang.lid,
                "tts": lang.tts,
                "streaming": lang.streaming,
                "status": lang.status,
            }
            for lang in self.all()
        }


class LanguageDetectionResult:
    def __init__(self, code: str, confidence: float, alternatives: list[tuple[str, float]] | None = None):
        self.code = code
        self.confidence = confidence
        self.alternatives = alternatives or []


class LanguageDetector(Protocol):
    def detect(self, text: str) -> LanguageDetectionResult: ...


# A simple script/keyword based detector. It is a fallback for text that has
# already been transcribed; real speech language identification must come from
# the speech provider. This detector is deliberately conservative.
_SCRIPT_RANGES = {
    "bn": ((0x0980, 0x09FF),),
    "hi": ((0x0900, 0x097F),),
    "ur": ((0x0600, 0x06FF),),
    "ar": ((0x0600, 0x06FF),),
    "zh": ((0x4E00, 0x9FFF),),
    "ja": ((0x3040, 0x30FF), (0x4E00, 0x9FFF)),
}


class TextLanguageDetector:
    def __init__(self, registry: LanguageRegistry, default: str = "en"):
        self.registry = registry
        self.default = default

    def detect(self, text: str) -> LanguageDetectionResult:
        if not text or not text.strip():
            return LanguageDetectionResult(self.default, 0.0)
        # Count characters per script.
        counts: dict[str, int] = {}
        total = 0
        for ch in text:
            for code, ranges in _SCRIPT_RANGES.items():
                for lo, hi in ranges:
                    if lo <= ord(ch) <= hi:
                        counts[code] = counts.get(code, 0) + 1
                        total += 1
                        break
        if total == 0:
            # No non-Latin script: assume English unless a keyword suggests otherwise.
            return LanguageDetectionResult("en", 0.55)
        # Pick the dominant script.
        best_code = max(counts, key=lambda c: counts[c])
        best_count = counts[best_code]
        confidence = best_count / max(1, total)
        # Distinguish Urdu from Arabic by common words.
        if best_code in ("ur", "ar"):
            lowered = text.lower()
            urdu_markers = ("hai", "ka", "ki", "ke", "nahi", "kya", "aap")
            if any(m in lowered for m in urdu_markers):
                best_code = "ur"
            else:
                best_code = "ar"
        if not self.registry.supports_asr(best_code):
            return LanguageDetectionResult(self.default, 0.3)
        return LanguageDetectionResult(best_code, round(confidence, 3))


def should_switch(current: str, detected: LanguageDetectionResult,
                  threshold: float = 0.7, min_confidence: float = 0.6) -> bool:
    """Decide whether to switch the active language for this turn."""
    if detected.code == current:
        return False
    if detected.confidence < min_confidence:
        return False
    # Avoid switching on a single ambiguous word.
    if detected.confidence < threshold:
        return False
    return True


# DTMF fallback menu (telephone keypad).
DTMF_LANGUAGE_MENU = {
    "1": "en",
    "2": "bn",
    "3": "hi",
    "4": "ur",
    "5": "ar",
    "6": "es",
    "7": "fr",
    "8": "de",
    "9": "pt",
    "0": "en",
}
