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
            raise EngineConfigurationError("Set HIFIELD_API_KEY and HIFIELD_MODEL in engine/.env.")
        routes = []
        try:
            configured = json.loads(__import__("os").getenv("HIFIELD_MODEL_ROUTES", "{}"))
            routes = configured.get("default", {}).get("candidates", [])
        except (ValueError, AttributeError):
            routes = []
        candidates = [settings.model]
        for item in routes:
            if isinstance(item, dict) and item.get("provider") == "openai_compatible" and item.get("model"):
                candidates.append(item["model"])
        candidates.extend(x.strip() for x in __import__("os").getenv("HIFIELD_MODEL_FALLBACKS", "").split(",") if x.strip())
        candidates = list(dict.fromkeys(candidates))
        last_error = None
        for model in candidates:
            payload = {"model": model, "messages": [{"role":"system","content":system_prompt},{"role":"user","content":user_prompt}], "temperature":0.8, "max_tokens":settings.max_output_tokens, "response_format":{"type":"json_object"}}
            request = urllib.request.Request(f"{settings.api_base}/chat/completions",data=json.dumps(payload).encode("utf-8"),headers={"Authorization":f"Bearer {settings.api_key}","Content-Type":"application/json"},method="POST")
            try:
                with urllib.request.urlopen(request,timeout=settings.request_timeout) as response:
                    result=json.loads(response.read().decode("utf-8"))
                parsed=json.loads(result["choices"][0]["message"]["content"])
                if not isinstance(parsed,dict): raise ValueError("Model response must be a JSON object.")
                usage=result.get("usage") or {}
                try:
                    from .platform_services import record_usage_event
                    total=usage.get("total_tokens") or (usage.get("prompt_tokens",0)+usage.get("completion_tokens",0))
                    if total: record_usage_event(None,"creative_text","openai_compatible",model,float(total),"tokens",{"usage":usage})
                except Exception:
                    pass
                return parsed
            except urllib.error.HTTPError as exc:
                detail=exc.read().decode("utf-8",errors="replace")[:1000]
                last_error=ModelProviderError(f"Model {model} returned HTTP {exc.code}: {detail}")
                if exc.code not in (429,500,502,503,504): raise last_error from exc
            except (urllib.error.URLError,TimeoutError) as exc:
                last_error=ModelProviderError(f"Could not reach model {model}: {exc}")
            except (KeyError,IndexError,TypeError,json.JSONDecodeError,ValueError) as exc:
                raise ModelProviderError(f"Model {model} returned an invalid structured response: {exc}") from exc
        raise last_error or ModelProviderError("No model route could complete the request.")

def get_provider():
    if settings.provider != "openai_compatible":
        raise EngineConfigurationError(f"Unsupported provider adapter: {settings.provider}")
    return OpenAICompatibleProvider()
