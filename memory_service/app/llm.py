import json
import requests

from .config import settings


class LLMError(Exception):
    pass


def _extract_json(text):
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return "{}"
    return text[start : end + 1]


def ollama_chat(prompt, system=None, temperature=0.2):
    url = settings.ollama_base_url.rstrip("/") + "/api/chat"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": settings.ollama_chat_model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }

    try:
        resp = requests.post(url, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        return data.get("message", {}).get("content", "")
    except requests.RequestException as exc:
        raise LLMError(str(exc)) from exc


def embed_text(text):
    url = settings.ollama_base_url.rstrip("/") + "/api/embeddings"
    payload = {"model": settings.ollama_embed_model, "prompt": text}

    try:
        resp = requests.post(url, json=payload, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        return data.get("embedding")
    except requests.RequestException as exc:
        raise LLMError(str(exc)) from exc


def embed_texts(texts):
    embeddings = []
    for text in texts:
        embeddings.append(embed_text(text))
    return embeddings


def openai_compat_chat(base_url, api_key, model, messages, temperature=0.2, timeout=120):
    if not api_key:
        raise LLMError("API key not set")

    base_url = base_url.rstrip("/")
    url = f"{base_url}/chat/completions"

    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "temperature": temperature,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        return data.get("choices", [{}])[0].get("message", {}).get("content", "")
    except requests.RequestException as exc:
        raise LLMError(str(exc)) from exc


def deepseek_chat(messages, temperature=0.2):
    return openai_compat_chat(
        settings.deepseek_base_url,
        settings.deepseek_api_key,
        settings.deepseek_model,
        messages,
        temperature=temperature,
        timeout=settings.deepseek_timeout_seconds,
    )


def build_memory_update(text, existing_profile):
    system = (
        "You are a memory extraction assistant. "
        "Extract stable user profile updates and key semantic facts. "
        "Respond with strict JSON only."
    )

    prompt = (
        "Input text:\n"
        f"{text}\n\n"
        "Existing profile (JSON, may be empty):\n"
        f"{json.dumps(existing_profile, ensure_ascii=False)}\n\n"
        "Return ONLY valid JSON with keys:\n"
        "profile_updates (object), semantic_facts (array of strings), "
        "event_summary (string).\n\n"
        "Rules:\n"
        "- profile_updates only for stable facts or preferences.\n"
        "- semantic_facts are short, high-value facts.\n"
        "- event_summary is one short sentence.\n"
        "- If nothing, use empty object/list and a brief summary."
    )

    try:
        raw = ollama_chat(prompt, system=system, temperature=0.1)
        json_str = _extract_json(raw)
        data = json.loads(json_str)
        return {
            "profile_updates": data.get("profile_updates", {}) or {},
            "semantic_facts": data.get("semantic_facts", []) or [],
            "event_summary": data.get("event_summary", ""),
        }
    except (LLMError, json.JSONDecodeError):
        fallback_summary = text[:200].strip()
        return {
            "profile_updates": {},
            "semantic_facts": [],
            "event_summary": fallback_summary,
        }
