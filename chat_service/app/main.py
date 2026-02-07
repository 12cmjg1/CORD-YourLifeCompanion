import json
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .config import settings
from . import llm, memory_client


app = FastAPI(title="chat-service", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


class ChatRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    question: str = Field(..., min_length=1)
    top_k: Optional[int] = None
    style: Optional[str] = None
    provider: Optional[str] = None
    debug: bool = False


class ChatResponse(BaseModel):
    answer: str
    profile: Optional[Dict[str, Any]] = None
    memory_snippets: Optional[List[Dict[str, Any]]] = None
    summaries: Optional[List[Dict[str, Any]]] = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    k = req.top_k or settings.top_k

    try:
        profile = memory_client.get_profile(req.user_id)
        snippets = memory_client.search_memory(req.user_id, req.question, k)
        summaries = memory_client.get_summaries(req.user_id, limit=3)
    except memory_client.MemoryServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    profile_json = json.dumps(profile, ensure_ascii=False)
    snippet_lines = []
    for idx, item in enumerate(snippets, start=1):
        text = item.get("text", "")
        snippet_lines.append(f"{idx}. {text}")

    snippets_block = "\n".join(snippet_lines) if snippet_lines else "(none)"

    summary_lines = []
    for item in summaries:
        summary_text = item.get("summary_text", "")
        period_key = item.get("period_key", "")
        if summary_text:
            summary_lines.append(f"- [{period_key}] {summary_text}")
    summaries_block = "\n".join(summary_lines) if summary_lines else "(none)"

    system = (
        "You are a helpful assistant. Use user memory when relevant. "
        "If memory does not contain the answer, say you do not know. "
        "Keep responses concise and direct unless the user requests otherwise."
    )

    style_text = (req.style or "").strip()

    prompt = (
        "User profile (stable facts):\n"
        f"{profile_json}\n\n"
        "Weekly summaries (recap):\n"
        f"{summaries_block}\n\n"
        "Relevant memory snippets:\n"
        f"{snippets_block}\n\n"
        "User question:\n"
        f"{req.question}\n\n"
    )

    if style_text:
        prompt += f"Answer style requirement:\n{style_text}\n\n"

    prompt += "Answer in the same language as the question."

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": prompt},
    ]

    try:
        provider = (req.provider or settings.chat_provider or "ollama").strip().lower()
        if provider == "ollama":
            answer = llm.ollama_chat(prompt, system=system, temperature=0.2)
        elif provider in ("deepseek", "openai", "qwen", "tongyi", "aliyun"):
            if provider == "openai":
                base_url = settings.openai_base_url
                api_key = settings.openai_api_key
                model = settings.openai_model
                timeout = settings.deepseek_timeout_seconds
            elif provider in ("qwen", "tongyi", "aliyun"):
                base_url = settings.qwen_base_url
                api_key = settings.qwen_api_key
                model = settings.qwen_model
                timeout = settings.deepseek_timeout_seconds
            else:
                base_url = settings.deepseek_base_url
                api_key = settings.deepseek_api_key
                model = settings.deepseek_model
                timeout = settings.deepseek_timeout_seconds

            answer = llm.openai_compat_chat(
                base_url,
                api_key,
                model,
                messages,
                temperature=0.2,
                timeout=timeout,
            )
        else:
            raise llm.LLMError(f"Unsupported CHAT_PROVIDER: {provider}")
    except llm.LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if req.debug:
        return ChatResponse(
            answer=answer,
            profile=profile,
            memory_snippets=snippets,
            summaries=summaries,
        )

    return ChatResponse(answer=answer)
