"""Extracted methods (part 1) for OmniRouteClient."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterable
from typing import TYPE_CHECKING, Any

import aiohttp

from .client import CannotConnect, InvalidAuth, ModelNotFoundError, OmniRouteError
from .const import LOGGER
from .omniroute_spec_helpers import (
    DEFAULT_MAX_RETRIES_PER_MODEL,
    RETRY_STATUS_CODES,
    compute_backoff_seconds,
)


class _OmniRouteClientPart1Mixin:
    """Mixin part 1 for OmniRouteClient."""

    if TYPE_CHECKING:
        import aiohttp

        _session: aiohttp.ClientSession
        _api_key: str | None
        _timeout: float
        _v1_url: str
        _root_url: str
        _compression_enabled: bool

        def _get_headers(self) -> dict[str, str]: ...

    async def _async_post_json(
        self,
        url: str,
        payload: dict[str, Any],
        operation: str,
        model_for_404: str | None = None,
    ) -> dict[str, Any]:
        """POST JSON payload with Retry-After backoff and uniform error mapping."""
        headers = self._get_headers()
        headers["Content-Type"] = "application/json"
        for attempt in range(DEFAULT_MAX_RETRIES_PER_MODEL + 1):
            try:
                async with asyncio.timeout(self._timeout):
                    async with self._session.post(
                        url, headers=headers, json=payload
                    ) as resp:
                        if resp.status == 401:
                            raise InvalidAuth("Invalid authentication token")
                        if resp.status == 404 and model_for_404 is not None:
                            raise ModelNotFoundError(
                                f"Model '{model_for_404}' not found"
                            )
                        if (
                            resp.status in RETRY_STATUS_CODES
                            and attempt < DEFAULT_MAX_RETRIES_PER_MODEL
                        ):
                            resp_headers = getattr(resp, "headers", None)
                            retry_after = (
                                resp_headers.get("Retry-After")
                                if resp_headers is not None
                                and hasattr(resp_headers, "get")
                                else None
                            )
                            delay = compute_backoff_seconds(
                                attempt, retry_after_header=retry_after
                            )
                            LOGGER.debug(
                                "Retrying %s after HTTP %s in %.2fs (attempt %d)",
                                operation,
                                resp.status,
                                delay,
                                attempt + 1,
                            )
                            await asyncio.sleep(delay)
                            continue
                        if resp.status != 200:
                            raise OmniRouteError(
                                f"HTTP {resp.status} during {operation}: {await resp.text()}"
                            )
                        return await resp.json()
            except (TimeoutError, aiohttp.ClientError) as err:
                if attempt < DEFAULT_MAX_RETRIES_PER_MODEL:
                    await asyncio.sleep(compute_backoff_seconds(attempt))
                    continue
                raise CannotConnect(
                    f"Connection error during {operation}: {err}"
                ) from err
            except (InvalidAuth, ModelNotFoundError, OmniRouteError):
                raise
            except Exception as err:
                raise OmniRouteError(
                    f"Unexpected error during {operation}: {err}"
                ) from err
        raise OmniRouteError(f"Exhausted retries during {operation}")

    async def async_chat_completion(
        self,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float = 0.7,
        top_p: float = 1.0,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send chat completion request."""
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "top_p": top_p,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if tools:
            payload["tools"] = tools
        if tool_choice:
            payload["tool_choice"] = tool_choice
        return await self._async_post_json(
            f"{self._v1_url}/chat/completions",
            payload,
            "chat completion",
            model_for_404=model,
        )

    async def async_create_embeddings(
        self,
        model: str,
        input_text: str | list[str],
    ) -> list[list[float]]:
        """Generate text embeddings."""
        data = await self._async_post_json(
            f"{self._v1_url}/embeddings",
            {"model": model, "input": input_text},
            "embeddings",
        )
        return [item["embedding"] for item in data.get("data", [])]

    async def async_text_to_speech(
        self,
        text: str,
        model: str = "tts-latest",
        voice: str = "Puck",
        response_format: str = "mp3",
        speed: float = 1.0,
    ) -> bytes:
        """Synthesize text into speech audio bytes."""
        url = f"{self._v1_url}/audio/speech"
        headers = self._get_headers()
        headers["Content-Type"] = "application/json"

        payload = {
            "model": model,
            "input": text,
            "voice": voice,
            "response_format": response_format,
            "speed": speed,
        }

        try:
            async with asyncio.timeout(self._timeout):
                async with self._session.post(
                    url, headers=headers, json=payload
                ) as resp:
                    if resp.status == 401:
                        raise InvalidAuth("Invalid authentication token")
                    if resp.status != 200:
                        raise OmniRouteError(
                            f"HTTP {resp.status} during TTS synthesis: {await resp.text()}"
                        )
                    return await resp.read()
        except (TimeoutError, aiohttp.ClientError) as err:
            raise CannotConnect(f"Connection error during TTS: {err}") from err
        except (InvalidAuth, OmniRouteError):
            raise
        except Exception as err:
            raise OmniRouteError(f"Unexpected error during TTS: {err}") from err

    async def async_speech_to_text(
        self,
        audio_data: bytes,
        model: str = "stt-latest",
        language: str | None = None,
        response_format: str = "json",
    ) -> str:
        """Transcribe speech audio bytes to text."""
        url = f"{self._v1_url}/audio/transcriptions"
        headers = self._get_headers()
        headers.pop("Content-Type", None)

        data = aiohttp.FormData()
        is_ogg = audio_data.startswith(b"OggS")
        data.add_field(
            "file",
            audio_data,
            filename="audio.ogg" if is_ogg else "audio.wav",
            content_type="audio/ogg" if is_ogg else "audio/wav",
        )
        data.add_field("model", model)
        data.add_field("response_format", response_format)
        if language:
            data.add_field("language", language)

        try:
            async with asyncio.timeout(self._timeout):
                async with self._session.post(url, headers=headers, data=data) as resp:
                    if resp.status == 401:
                        raise InvalidAuth("Invalid authentication token")
                    if resp.status != 200:
                        raise OmniRouteError(
                            f"HTTP {resp.status} during transcription: {await resp.text()}"
                        )
                    if response_format == "json":
                        result = await resp.json()
                        return result.get("text", "")
                    return await resp.text()
        except (TimeoutError, aiohttp.ClientError) as err:
            raise CannotConnect(f"Connection error during STT: {err}") from err
        except (InvalidAuth, OmniRouteError):
            raise
        except Exception as err:
            raise OmniRouteError(f"Unexpected error during STT: {err}") from err

    async def async_generate_image(
        self,
        prompt: str,
        model: str = "flux-schnell",
        size: str = "1024x1024",
        quality: str = "standard",
        n: int = 1,
    ) -> list[str]:
        """Generate images matching prompt."""
        data = await self._async_post_json(
            f"{self._v1_url}/images/generations",
            {
                "model": model,
                "prompt": prompt,
                "size": size,
                "quality": quality,
                "n": n,
            },
            "image generation",
        )
        return [
            item.get("url") or item.get("b64_json", "") for item in data.get("data", [])
        ]

    async def async_flush_cache(self) -> bool:
        """Clear route and model resolution caches in OmniRoute."""
        url = f"{self._root_url}/api/cli-tools/flush-cache"
        headers = self._get_headers()
        try:
            async with asyncio.timeout(10.0):
                async with self._session.post(url, headers=headers) as resp:
                    if resp.status in (200, 204):
                        return True
                    fallback_url = f"{self._root_url}/api/cache/clear"
                    async with self._session.post(
                        fallback_url, headers=headers
                    ) as fb_resp:
                        return fb_resp.status in (200, 204)
        except Exception as exc:
            LOGGER.debug("Cache flush endpoint failed: %s", exc)
            return False

    async def async_generate_embedding(
        self,
        input_text: str | list[str],
        model: str = "text-embedding-3-small",
    ) -> list[float] | list[list[float]]:
        """Generate text vector embeddings."""
        data = await self._async_post_json(
            f"{self._v1_url}/embeddings",
            {"model": model, "input": input_text},
            "embedding",
        )
        res_data = data.get("data", [])
        if isinstance(input_text, list):
            return [item.get("embedding", []) for item in res_data]
        if res_data:
            return res_data[0].get("embedding", [])
        return []

    async def async_analyze_camera_image(
        self,
        image_bytes: bytes,
        prompt: str = "Describe in detail what you see in this security camera snapshot.",
        model: str | None = None,
    ) -> dict[str, Any]:
        """Analyze a camera image using multimodal vision."""
        import base64

        b64_image = base64.b64encode(image_bytes).decode("ascii")
        data_uri = f"data:image/jpeg;base64,{b64_image}"
        chosen_model = model or "coding-cascade"

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            }
        ]

        start = time.perf_counter()
        resp = await self.async_chat_completion(messages=messages, model=chosen_model)
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        choices = resp.get("choices", [])
        content = ""
        if choices and "message" in choices[0]:
            content = str(choices[0]["message"].get("content", ""))

        return {
            "response": content,
            "model": chosen_model,
            "latency_ms": latency_ms,
            "usage": resp.get("usage", {}),
        }

    async def async_chat_completion_stream(
        self,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float = 0.7,
        top_p: float = 1.0,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
    ) -> AsyncIterable[dict[str, Any]]:
        """Send chat completion request with streaming."""
        import json

        url = f"{self._v1_url}/chat/completions"
        headers = self._get_headers()
        headers["Content-Type"] = "application/json"

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "top_p": top_p,
            "stream": True,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if tools:
            payload["tools"] = tools
        if tool_choice:
            payload["tool_choice"] = tool_choice

        try:
            async with self._session.post(
                url,
                headers=headers,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=self._timeout),
            ) as resp:
                if resp.status == 401:
                    raise InvalidAuth("Invalid authentication token")
                if resp.status == 404:
                    raise ModelNotFoundError(f"Model '{model}' not found")
                if resp.status != 200:
                    raise OmniRouteError(
                        f"HTTP {resp.status} during chat completion stream: {await resp.text()}"
                    )

                async for raw_line in resp.content:
                    if not raw_line:
                        continue
                    line_str = raw_line.decode("utf-8").strip()
                    if line_str.startswith("data: "):
                        data_str = line_str[6:]
                        if data_str == "[DONE]":
                            break
                        try:
                            yield json.loads(data_str)
                        except json.JSONDecodeError:
                            LOGGER.debug("Could not decode stream line: %s", line_str)
        except (TimeoutError, aiohttp.ClientError) as err:
            raise CannotConnect(
                f"Connection error during chat completion stream: {err}"
            ) from err
        except (InvalidAuth, ModelNotFoundError, OmniRouteError):
            raise
        except Exception as err:
            raise OmniRouteError(
                f"Unexpected error during chat completion stream: {err}"
            ) from err

    async def async_text_to_speech_stream(
        self,
        text: str,
        model: str = "tts-latest",
        voice: str = "Puck",
        response_format: str = "mp3",
        speed: float = 1.0,
    ) -> AsyncIterable[bytes]:
        """Synthesize text into speech audio bytes as a stream."""
        url = f"{self._v1_url}/audio/speech"
        headers = self._get_headers()
        headers["Content-Type"] = "application/json"

        payload = {
            "model": model,
            "input": text,
            "voice": voice,
            "response_format": response_format,
            "speed": speed,
        }

        try:
            async with self._session.post(
                url,
                headers=headers,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=self._timeout),
            ) as resp:
                if resp.status == 401:
                    raise InvalidAuth("Invalid authentication token")
                if resp.status != 200:
                    raise OmniRouteError(
                        f"HTTP {resp.status} during TTS synthesis stream: {await resp.text()}"
                    )

                async for chunk in resp.content.iter_chunked(1024):
                    yield chunk
        except (TimeoutError, aiohttp.ClientError) as err:
            raise CannotConnect(f"Connection error during TTS stream: {err}") from err
        except (InvalidAuth, OmniRouteError):
            raise
        except Exception as err:
            raise OmniRouteError(f"Unexpected error during TTS stream: {err}") from err
