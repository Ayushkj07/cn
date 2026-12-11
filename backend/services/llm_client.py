import asyncio
import base64
import json
from typing import Any, Dict, List, Optional

import httpx

from backend.core.config import Settings


class AIConfigurationError(RuntimeError):
    """Raised when no valid AI API key is configured."""


class AIExecutionError(RuntimeError):
    """Raised when the configured AI provider fails or returns invalid output."""


class MultimodalLLMClient:
    """Real multimodal LLM client supporting Gemini and OpenAI with strict JSON output."""

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def provider_name(self) -> str:
        return self.settings.AI_PROVIDER.lower().strip()

    @property
    def model_name(self) -> str:
        if self.provider_name == "openai":
            return self.settings.OPENAI_MODEL
        return self.settings.GEMINI_MODEL

    def ensure_configured(self) -> None:
        if not self.settings.is_ai_configured:
            if self.provider_name == "openai":
                raise AIConfigurationError(
                    "AI provider 'openai' is not configured. Set OPENAI_API_KEY in backend .env."
                )
            raise AIConfigurationError(
                "AI provider 'gemini' is not configured. Set GEMINI_API_KEY in backend .env."
            )

    async def generate_structured_json(
        self,
        system_prompt: str,
        user_prompt: str,
        multimodal_parts: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.1,
    ) -> Dict[str, Any]:
        """Call the configured LLM provider with text + optional image/audio parts and parse JSON."""
        self.ensure_configured()
        multimodal_parts = multimodal_parts or []

        if self.provider_name == "gemini":
            return await self._call_gemini(system_prompt, user_prompt, multimodal_parts, temperature)
        elif self.provider_name == "openai":
            return await self._call_openai(system_prompt, user_prompt, multimodal_parts, temperature)
        else:
            raise AIConfigurationError(f"Unsupported AI_PROVIDER '{self.provider_name}'. Use 'gemini' or 'openai'.")

    async def _call_gemini(
        self,
        system_prompt: str,
        user_prompt: str,
        multimodal_parts: List[Dict[str, Any]],
        temperature: float,
    ) -> Dict[str, Any]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.GEMINI_MODEL}:generateContent?key={self.settings.GEMINI_API_KEY}"
        )

        parts: List[Dict[str, Any]] = [{"text": user_prompt}]
        for item in multimodal_parts:
            if item.get("label"):
                parts.append({"text": f"[Attached Media Label: {item['label']}]"})
            parts.append(
                {
                    "inline_data": {
                        "mime_type": item["mime_type"],
                        "data": item["data_base64"],
                    }
                }
            )

        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }

        resp = None
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=90.0) as client:
                    resp = await client.post(url, json=payload)
            except httpx.HTTPError as exc:
                if attempt < 2:
                    await asyncio.sleep(2 ** (attempt + 1))
                    continue
                raise AIExecutionError(f"Gemini API network error: {exc}") from exc

            if resp.status_code in (429, 503) and attempt < 2:
                await asyncio.sleep(2 ** (attempt + 1))
                continue
            break

        assert resp is not None
        if resp.status_code != 200:
            raise AIExecutionError(f"Gemini API error ({resp.status_code}): {resp.text[:500]}")

        body = resp.json()
        try:
            parts_out = body["candidates"][0]["content"]["parts"]
            non_thought_texts = [
                p["text"] for p in parts_out if isinstance(p, dict) and "text" in p and not p.get("thought")
            ]
            if non_thought_texts:
                raw_text = non_thought_texts[-1]
            else:
                raw_text = next(p["text"] for p in parts_out if isinstance(p, dict) and "text" in p)
        except (KeyError, IndexError, TypeError, StopIteration) as exc:
            raise AIExecutionError(f"Unexpected Gemini response structure: {body}") from exc

        return self._parse_json_response(raw_text)

    async def _call_openai(
        self,
        system_prompt: str,
        user_prompt: str,
        multimodal_parts: List[Dict[str, Any]],
        temperature: float,
    ) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.settings.OPENAI_API_KEY}",
        }

        # Transcribe any audio parts via Whisper first if using OpenAI
        audio_transcripts: List[str] = []
        image_blocks: List[Dict[str, Any]] = []
        for item in multimodal_parts:
            if item.get("kind") == "audio":
                transcript = await self._transcribe_openai_audio(
                    filename=item.get("label", "audio.wav"),
                    mime_type=item["mime_type"],
                    audio_bytes=base64.b64decode(item["data_base64"]),
                )
                audio_transcripts.append(f"[Audio Transcript for {item.get('label', 'audio')}]\n{transcript}")
            elif item.get("kind") == "image":
                if item.get("label"):
                    image_blocks.append({"type": "text", "text": f"[Attached Image Label: {item['label']}]"})
                image_blocks.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{item['mime_type']};base64,{item['data_base64']}"},
                    }
                )

        combined_prompt = user_prompt
        if audio_transcripts:
            combined_prompt += "\n\n" + "\n\n".join(audio_transcripts)

        user_content: List[Dict[str, Any]] = [{"type": "text", "text": combined_prompt}, *image_blocks]

        payload = {
            "model": self.settings.OPENAI_MODEL,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers=headers,
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise AIExecutionError(f"OpenAI API network error: {exc}") from exc

        if resp.status_code != 200:
            raise AIExecutionError(f"OpenAI API error ({resp.status_code}): {resp.text[:500]}")

        body = resp.json()
        try:
            raw_text = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIExecutionError(f"Unexpected OpenAI response structure: {body}") from exc

        return self._parse_json_response(raw_text)

    async def _transcribe_openai_audio(self, filename: str, mime_type: str, audio_bytes: bytes) -> str:
        headers = {"Authorization": f"Bearer {self.settings.OPENAI_API_KEY}"}
        files = {"file": (filename, audio_bytes, mime_type)}
        data = {"model": "whisper-1"}
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/audio/transcriptions",
                    headers=headers,
                    data=data,
                    files=files,
                )
        except httpx.HTTPError as exc:
            raise AIExecutionError(f"OpenAI Whisper network error: {exc}") from exc

        if resp.status_code != 200:
            raise AIExecutionError(f"OpenAI Whisper error ({resp.status_code}): {resp.text[:500]}")
        return resp.json().get("text", "")

    @staticmethod
    def _parse_json_response(raw_text: str) -> Dict[str, Any]:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip().startswith("```"):
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise AIExecutionError(f"AI returned invalid JSON: {exc}. Raw output: {cleaned[:300]}") from exc
        if not isinstance(parsed, dict):
            raise AIExecutionError("AI JSON output must be a JSON object.")
        return parsed
