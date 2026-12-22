import json
import urllib.error
import urllib.request
from .config import settings

class EngineConfigurationError(RuntimeError):
    pass

class ModelProviderError(RuntimeError):
    pass

class OpenAICompatibleProvider:
    """Adapter for any provider exposing the OpenAI-compatible chat completions API."""

    name = "openai_compatible"

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict:
        if not settings.api_key or not settings.model:
            raise EngineConfigurationError(
                "The creative engine is installed, but no model is configured. Set HIFIELD_API_KEY and HIFIELD_MODEL in engine/.env."
            )

        payload = {
            "model": settings.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.8,
            "max_tokens": settings.max_output_tokens,
            "response_format": {"type": "json_object"},
        }
        request = urllib.request.Request(
            f"{settings.api_base}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {settings.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=settings.request_timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
            text = result["choices"][0]["message"]["content"]
            parsed = json.loads(text)
            if not isinstance(parsed, dict):
                raise ValueError("Model response must be a JSON object.")
            return parsed
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1200]
            raise ModelProviderError(f"Model provider returned HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise ModelProviderError(f"Could not reach the configured model provider: {exc}") from exc
        except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValueError) as exc:
            raise ModelProviderError(f"Model returned an invalid structured response: {exc}") from exc

def get_provider():
    if settings.provider != "openai_compatible":
        raise EngineConfigurationError(f"Unsupported provider adapter: {settings.provider}")
    return OpenAICompatibleProvider()
