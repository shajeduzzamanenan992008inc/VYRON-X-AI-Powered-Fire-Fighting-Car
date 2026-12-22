"""Server-side OpenAI/Gemini text assistant for VYRON-X.

The model can explain live telemetry but has no hardware tools. Device commands
remain on the separate deterministic Hub/SafetyGate path.
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import threading
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

from .voice import ConversationContext


class AIConfigError(RuntimeError):
    pass


class AIProviderError(RuntimeError):
    pass


class AIInputError(AIProviderError):
    pass


MAX_AI_RESPONSE_BYTES = 2 * 1024 * 1024


def _read_bounded_response(response) -> bytes:
    content_length = response.headers.get("Content-Length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except (TypeError, ValueError):
            declared_length = 0
        if declared_length > MAX_AI_RESPONSE_BYTES:
            raise AIProviderError("cloud AI response exceeds size limit")
    body = response.read(MAX_AI_RESPONSE_BYTES + 1)
    if len(body) > MAX_AI_RESPONSE_BYTES:
        raise AIProviderError("cloud AI response exceeds size limit")
    return body


def _post_json(url: str, payload: dict, headers: dict, timeout: float) -> dict:
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
            value = json.loads(_read_bounded_response(response).decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise AIProviderError("cloud AI returned HTTP %d" % error.code) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        raise AIProviderError("cloud AI request failed: %s" % type(error).__name__) from None
    if not isinstance(value, dict):
        raise AIProviderError("cloud AI returned a malformed response")
    return value


def _openai_answer(data: dict, missing_text_error: str) -> str:
    direct = data.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    output = data.get("output", [])
    if not isinstance(output, list):
        raise AIProviderError("OpenAI returned a malformed response")
    answer_parts = []
    for item in output:
        if not isinstance(item, dict):
            continue
        content = item.get("content", [])
        if not isinstance(content, list):
            raise AIProviderError("OpenAI returned a malformed response")
        for part in content:
            if (isinstance(part, dict) and part.get("type") == "output_text"
                    and isinstance(part.get("text"), str)):
                answer_parts.append(part["text"])
    answer = "\n".join(part for part in answer_parts if part.strip())
    if not answer:
        raise AIProviderError(missing_text_error)
    return answer


def _gemini_answer(data: dict, missing_text_error: str) -> str:
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError):
        raise AIProviderError(missing_text_error) from None
    if not isinstance(parts, list):
        raise AIProviderError(missing_text_error)
    answer_parts = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        text = part.get("text", "")
        if not isinstance(text, str):
            raise AIProviderError(missing_text_error)
        answer_parts.append(text)
    answer = "\n".join(answer_parts)
    if not answer.strip():
        raise AIProviderError(missing_text_error)
    return answer


class CloudTextAI:
    def __init__(self, provider: str, api_key: str, model: str,
                 timeout: float = 25.0,
                 transport: Callable[[str, dict, dict, float], dict] | None = None):
        provider = provider.strip().lower()
        if provider not in ("openai", "gemini"):
            raise AIConfigError("provider must be openai or gemini")
        if not api_key or api_key.startswith("CHANGE_ME"):
            raise AIConfigError("selected cloud AI API key is missing or a placeholder")
        if not model or len(model) > 120:
            raise AIConfigError("model name is empty or invalid")
        self.provider_name = provider
        self.api_key = api_key
        self.model = model
        self.timeout = max(3.0, min(float(timeout), 60.0))
        self._transport = transport or _post_json
        self.available = True

    def converse(self, text: str, context: ConversationContext, language: str) -> str:
        question = (text or "").strip()
        if not question:
            raise AIInputError("question is empty")
        if len(question) > 4000:
            raise AIInputError("question exceeds 4000 characters")
        snapshot = "\n".join(context.summary_lines())
        system = (
            "You are the VYRON-X Fire Fighting Car text assistant. Reply in the user's "
            "language (language code: %s). Use only this telemetry snapshot for live-state "
            "claims. Unknown values must be described as unknown. Flame sensors alone do "
            "not confirm a fire class. Never claim that the pump, motors, camera, recording, "
            "call audio or cloud storage is active unless the snapshot proves it. Never "
            "recommend bypassing safety interlocks. You cannot execute hardware commands; "
            "the dashboard routes commands through a separate authenticated Hub and "
            "deterministic SafetyGate. Keep emergency instructions conservative.\n\n"
            "Telemetry snapshot:\n%s"
        ) % (language or "en", snapshot)
        return self._openai(system, question) if self.provider_name == "openai" else self._gemini(system, question)

    def _openai(self, system: str, question: str) -> str:
        data = self._transport(
            "https://api.openai.com/v1/responses",
            {"model": self.model, "instructions": system,
             "input": question, "max_output_tokens": 500},
            {"Authorization": "Bearer " + self.api_key}, self.timeout,
        )
        answer = _openai_answer(data, "OpenAI returned no assistant text")
        return answer.strip()[:8000]

    def _gemini(self, system: str, question: str) -> str:
        url = "https://generativelanguage.googleapis.com/v1beta/models/" + urllib.parse.quote(self.model, safe="") + ":generateContent"
        data = self._transport(
            url,
            {"systemInstruction": {"parts": [{"text": system}]},
             "contents": [{"role": "user", "parts": [{"text": question}]}],
             "generationConfig": {"maxOutputTokens": 500}},
            {"x-goog-api-key": self.api_key}, self.timeout,
        )
        answer = _gemini_answer(data, "Gemini returned no assistant text")
        return answer.strip()[:8000]

    def analyze_image(self, jpeg: bytes, telemetry: dict | None = None,
                      language: str = "en") -> str:
        """Return a non-authoritative visual advisory for a camera JPEG.

        The model is explicitly instructed not to certify fire class, infer
        extinguisher suitability, or issue commands to motors/pumps.
        """
        if not isinstance(jpeg, bytes) or not jpeg or len(jpeg) > 8 * 1024 * 1024:
            raise AIInputError("camera frame must be 1 byte to 8 MB")
        if not (jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9")):
            raise AIInputError("camera frame is not a complete JPEG image")
        telemetry_text = json.dumps(telemetry or {}, ensure_ascii=False, separators=(",", ":"))[:4000]
        prompt = (
            "Provide a brief visual safety advisory in language code " + (language or "en") + ". "
            "Describe only visible observations such as possible smoke-like haze, flame-like light, "
            "people, obstacles, visibility and camera uncertainty. This image is not a certified "
            "fire detector. Do NOT confirm fire class, source, severity, or extinguishing-agent "
            "compatibility. Do NOT infer that the pump or motors should start. If uncertain, say so. "
            "Finish with: 'Human inspection required; no actuator action was taken.' "
            "Current sensor snapshot (may be stale or simulated): " + telemetry_text
        )
        image_data = base64.b64encode(jpeg).decode("ascii")
        if self.provider_name == "openai":
            data = self._transport(
                "https://api.openai.com/v1/responses",
                {
                    "model": self.model,
                    "instructions": "You are a cautious visual inspection assistant. Never control hardware.",
                    "input": [{
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": prompt},
                            {"type": "input_image",
                             "image_url": "data:image/jpeg;base64," + image_data,
                             "detail": "low"},
                        ],
                    }],
                    "max_output_tokens": 350,
                },
                {"Authorization": "Bearer " + self.api_key},
                self.timeout,
            )
            answer = _openai_answer(data, "OpenAI returned no visual advisory")
        else:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                + urllib.parse.quote(self.model, safe="")
                + ":generateContent"
            )
            data = self._transport(
                url,
                {
                    "systemInstruction": {
                        "parts": [{"text": "You are a cautious visual inspection assistant. Never control hardware."}]
                    },
                    "contents": [{
                        "role": "user",
                        "parts": [
                            {"text": prompt},
                            {"inline_data": {"mime_type": "image/jpeg", "data": image_data}},
                        ],
                    }],
                    "generationConfig": {"maxOutputTokens": 350},
                },
                {"x-goog-api-key": self.api_key},
                self.timeout,
            )
            answer = _gemini_answer(data, "Gemini returned no visual advisory")
        if not answer.strip():
            raise AIProviderError("vision provider returned an empty advisory")
        return answer.strip()[:5000]


class CloudAIFailover:
    """Try configured providers in order without converting provider failures to success."""

    def __init__(self, providers: list[CloudTextAI]):
        if len(providers) < 2:
            raise AIConfigError("failover requires at least two configured providers")
        self._providers = tuple(providers)
        self.provider_name = providers[0].provider_name
        self.fallback_provider_names = tuple(
            provider.provider_name for provider in providers[1:]
        )
        self.available = True
        self._last_provider_name = ""
        self._status_lock = threading.Lock()

    @property
    def last_provider_name(self) -> str:
        with self._status_lock:
            return self._last_provider_name

    def _call(self, method: str, *args) -> str:
        failures = []
        for provider in self._providers:
            try:
                result = getattr(provider, method)(*args)
            except AIInputError:
                raise
            except AIProviderError as error:
                failures.append("%s: %s" % (provider.provider_name, error))
                continue
            with self._status_lock:
                self._last_provider_name = provider.provider_name
            return result
        raise AIProviderError(
            "all configured AI providers failed (" + "; ".join(failures) + ")"
        ) from None

    def converse(self, text: str, context: ConversationContext, language: str) -> str:
        return self._call("converse", text, context, language)

    def analyze_image(self, jpeg: bytes, telemetry: dict | None = None,
                      language: str = "en") -> str:
        return self._call("analyze_image", jpeg, telemetry, language)


def create_provider(env=None, transport=None) -> CloudTextAI | CloudAIFailover | None:
    env = os.environ if env is None else env
    openai_key = str(env.get("OPENAI_API_KEY") or "").strip()
    gemini_key = str(env.get("GOOGLE_AI_API_KEY") or "").strip()
    selected = str(env.get("VYRON_AI_PROVIDER") or "auto").strip().lower()
    try:
        timeout = float(env.get("VYRON_AI_TIMEOUT_SECONDS") or 25)
    except (TypeError, ValueError):
        raise AIConfigError("VYRON_AI_TIMEOUT_SECONDS must be numeric") from None
    model = str(env.get("VYRON_AI_MODEL") or "").strip()

    if selected == "auto":
        choices = []
        if gemini_key and not gemini_key.startswith("CHANGE_ME"):
            choices.append(("gemini", gemini_key, "gemini-2.5-flash"))
        if openai_key and not openai_key.startswith("CHANGE_ME"):
            choices.append(("openai", openai_key, "gpt-4o-mini"))
        if not choices:
            return None
        providers = [
            CloudTextAI(
                name, key,
                model if index == 0 and model else default_model,
                timeout=timeout, transport=transport,
            )
            for index, (name, key, default_model) in enumerate(choices)
        ]
        return providers[0] if len(providers) == 1 else CloudAIFailover(providers)

    if selected == "openai":
        return CloudTextAI("openai", openai_key, model or "gpt-4o-mini",
                           timeout=timeout, transport=transport)
    if selected == "gemini":
        return CloudTextAI("gemini", gemini_key, model or "gemini-2.5-flash",
                           timeout=timeout, transport=transport)
    raise AIConfigError("VYRON_AI_PROVIDER must be auto, openai or gemini")


def transcribe_audio(api_key: str, audio: bytes, media_type: str,
                     model: str = "gpt-4o-mini-transcribe", timeout: float = 45.0,
                     transport=None) -> str:
    """Transcribe a browser audio clip without forcing a language."""
    if not api_key or api_key.startswith("CHANGE_ME"):
        raise AIConfigError("OpenAI speech-to-text API key is not configured")
    if not isinstance(audio, bytes) or not audio or len(audio) > 20 * 1024 * 1024:
        raise AIProviderError("audio size must be 1 byte to 20 MB")
    media_type = str(media_type).split(";", 1)[0].strip().lower()
    extension = {
        "audio/webm": "webm", "audio/ogg": "ogg", "audio/wav": "wav",
        "audio/x-wav": "wav", "audio/mpeg": "mp3", "audio/mp4": "m4a",
        "audio/m4a": "m4a",
    }.get(media_type)
    if extension is None:
        raise AIProviderError("unsupported audio content type")
    model = str(model or "gpt-4o-mini-transcribe").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", model):
        raise AIConfigError("speech model identifier is invalid")
    boundary = "----VYRONX" + secrets.token_hex(16)
    body = b"".join([
        ("--" + boundary + "\r\n"
         'Content-Disposition: form-data; name="model"\r\n\r\n'
         + model + "\r\n").encode("utf-8"),
        ("--" + boundary + "\r\n"
         'Content-Disposition: form-data; name="response_format"\r\n\r\n'
         "json\r\n").encode("utf-8"),
        ("--" + boundary + "\r\n"
         'Content-Disposition: form-data; name="file"; filename="vyron-audio.'
         + extension + '"\r\nContent-Type: ' + media_type
         + "\r\n\r\n").encode("utf-8"),
        audio,
        ("\r\n--" + boundary + "--\r\n").encode("ascii"),
    ])
    headers = {
        "Authorization": "Bearer " + api_key,
        "Content-Type": "multipart/form-data; boundary=" + boundary,
    }
    safe_timeout = max(3.0, min(float(timeout), 90.0))
    if transport is not None:
        result = transport("https://api.openai.com/v1/audio/transcriptions",
                           body, headers, safe_timeout)
    else:
        request = urllib.request.Request(
            "https://api.openai.com/v1/audio/transcriptions",
            data=body, headers=headers, method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=safe_timeout) as response:  # nosec B310
                result = json.loads(_read_bounded_response(response).decode("utf-8"))
        except urllib.error.HTTPError as error:
            raise AIProviderError("speech-to-text API returned HTTP %d" % error.code) from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            raise AIProviderError("speech-to-text request failed: %s" % type(error).__name__) from None
    if not isinstance(result, dict):
        raise AIProviderError("speech-to-text returned a malformed response")
    transcript = result.get("text")
    if not isinstance(transcript, str) or not transcript.strip():
        raise AIProviderError("speech-to-text returned an empty transcript")
    return transcript.strip()[:4000]
