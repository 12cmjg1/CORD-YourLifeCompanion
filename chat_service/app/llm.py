import requests

from .config import settings


class LLMError(Exception):
    pass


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
