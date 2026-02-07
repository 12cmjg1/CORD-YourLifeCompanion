import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta

from chromadb import PersistentClient

from .config import settings
from . import db, llm


_client = PersistentClient(path=settings.chroma_path)
_collection = _client.get_or_create_collection(
    name="memory", metadata={"hnsw:space": "cosine"}
)


def _normalize_fact(text):
    if text is None:
        return ""
    return " ".join(text.split()).strip().lower()


def _split_sentences(text):
    if not text:
        return []

    cleaned = text.strip()
    if not cleaned:
        return []

    paragraphs = re.split(r"\n{2,}", cleaned)
    sentences = []
    for para in paragraphs:
        para = re.sub(r"\s*\n\s*", " ", para.strip())
        if not para:
            continue
        parts = re.split(r"(?<=[\.\!\?\u3002\uFF01\uFF1F])\s+", para)
        for part in parts:
            part = part.strip()
            if part:
                sentences.append(part)
    return sentences


def _split_long_sentence(sentence, size, overlap):
    if size <= 0:
        return [sentence]
    pieces = []
    start = 0
    length = len(sentence)
    while start < length:
        end = min(length, start + size)
        pieces.append(sentence[start:end])
        if end >= length:
            break
        start = max(0, end - overlap) if overlap > 0 else end
    return pieces


def _chunk_text(text, size, overlap):
    if not text:
        return []

    sentences = _split_sentences(text)
    if not sentences:
        return []

    chunks = []
    current_sentences = []
    current_len = 0

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        if len(sentence) > size:
            if current_sentences:
                chunks.append(" ".join(current_sentences))
                current_sentences = []
                current_len = 0
            chunks.extend(_split_long_sentence(sentence, size, overlap))
            continue

        if current_len == 0:
            current_sentences = [sentence]
            current_len = len(sentence)
            continue

        projected = current_len + 1 + len(sentence)
        if projected <= size:
            current_sentences.append(sentence)
            current_len = projected
            continue

        chunks.append(" ".join(current_sentences))

        if overlap > 0:
            overlap_sentences = []
            overlap_len = 0
            for prev in reversed(current_sentences):
                candidate_len = overlap_len + (1 if overlap_len > 0 else 0) + len(prev)
                if candidate_len > overlap:
                    break
                overlap_sentences.insert(0, prev)
                overlap_len = candidate_len
            current_sentences = overlap_sentences + [sentence] if overlap_sentences else [sentence]
            current_len = sum(len(s) for s in current_sentences)
            if len(current_sentences) > 1:
                current_len += len(current_sentences) - 1
        else:
            current_sentences = [sentence]
            current_len = len(sentence)

    if current_sentences:
        chunks.append(" ".join(current_sentences))

    return chunks


def _log_markdown(user_id, summary, source, created_at):
    if not settings.enable_markdown_log:
        return

    date_str = created_at.split("T", 1)[0]
    dir_path = settings.markdown_log_dir
    os.makedirs(dir_path, exist_ok=True)
    file_path = os.path.join(dir_path, f"{date_str}.md")

    line = f"- [{created_at}] user_id={user_id} source={source or ''} summary={summary}\n"
    with open(file_path, "a", encoding="utf-8") as f:
        f.write(line)


def ingest_text(user_id, text, source=None, timestamp=None):
    db.ensure_user(user_id)

    created_at = timestamp or db.now_iso()
    existing_profile = db.get_profile(user_id)
    update = llm.build_memory_update(text, existing_profile)

    new_profile = dict(existing_profile)
    new_profile.update(update.get("profile_updates", {}))
    db.upsert_profile(user_id, new_profile)

    event_id = db.insert_event(
        user_id=user_id,
        text=text,
        summary=update.get("event_summary", ""),
        source=source,
        created_at=created_at,
    )

    semantic_facts = update.get("semantic_facts", [])
    normalized_existing = {
        _normalize_fact(item)
        for item in db.get_semantic_texts(user_id=user_id, limit=200)
    }
    deduped_facts = []
    seen = set()
    for fact in semantic_facts:
        norm = _normalize_fact(fact)
        if not norm:
            continue
        if norm in seen or norm in normalized_existing:
            continue
        seen.add(norm)
        deduped_facts.append(fact.strip())

    for fact in deduped_facts:
        db.insert_semantic(user_id=user_id, text=fact, source=source, created_at=created_at)

    chunks = _chunk_text(text, settings.chunk_size, settings.chunk_overlap)
    chunk_embeddings = None
    if chunks:
        try:
            chunk_embeddings = llm.embed_texts(chunks)
        except llm.LLMError:
            chunk_embeddings = None

    if chunks and chunk_embeddings:
        ids = [uuid.uuid4().hex for _ in chunks]
        metadatas = [
            {
                "user_id": user_id,
                "type": "episodic",
                "event_id": event_id,
                "source": source,
                "created_at": created_at,
                "chunk_index": idx,
            }
            for idx in range(len(chunks))
        ]
        _collection.add(
            ids=ids, documents=chunks, embeddings=chunk_embeddings, metadatas=metadatas
        )

    if deduped_facts:
        try:
            semantic_embeddings = llm.embed_texts(deduped_facts)
        except llm.LLMError:
            semantic_embeddings = None

        if semantic_embeddings:
            ids = [uuid.uuid4().hex for _ in deduped_facts]
            metadatas = [
                {
                    "user_id": user_id,
                    "type": "semantic",
                    "source": source,
                    "created_at": created_at,
                    "fact_index": idx,
                }
                for idx in range(len(deduped_facts))
            ]
            _collection.add(
                ids=ids,
                documents=deduped_facts,
                embeddings=semantic_embeddings,
                metadatas=metadatas,
            )

    _log_markdown(user_id, update.get("event_summary", ""), source, created_at)

    return {
        "status": "ok",
        "user_id": user_id,
        "event_id": event_id,
        "profile": new_profile,
        "semantic_facts": deduped_facts,
        "chunks_indexed": len(chunks),
    }


def search_memory(user_id, query, k):
    try:
        embedding = llm.embed_text(query)
    except llm.LLMError:
        return []

    results = _collection.query(
        query_embeddings=[embedding],
        n_results=k,
        where={"user_id": user_id},
        include=["documents", "metadatas", "distances"],
    )

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    output = []
    for doc, meta, dist in zip(documents, metadatas, distances):
        output.append({"text": doc, "metadata": meta, "distance": dist})

    return output


def delete_user_data(user_id):
    counts = db.delete_user_data(user_id)
    vector_deleted = False
    try:
        _collection.delete(where={"user_id": user_id})
        vector_deleted = True
    except Exception:
        vector_deleted = False

    return {
        "user_id": user_id,
        "deleted_counts": counts,
        "vector_deleted": vector_deleted,
    }


def get_summaries(user_id, limit=4):
    return db.get_summaries(user_id, limit=limit)


def _trim_text(text, max_len=200):
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    return text[:max_len].rstrip() + "..."


def _week_range_utc(now=None):
    now = now or datetime.utcnow()
    week_start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
        days=now.weekday()
    )
    start = week_start - timedelta(days=7)
    end = week_start
    iso_year, iso_week, _ = start.isocalendar()
    period_key = f"{iso_year}-W{iso_week:02d}"
    return start, end, period_key


def _build_summary_prompt(user_id, start_iso, end_iso, episodic_rows, semantic_rows):
    episodic_lines = []
    semantic_lines = []

    for row in episodic_rows:
        text = row["summary"] or row["text"]
        episodic_lines.append(f"- {_trim_text(text)}")

    for row in semantic_rows:
        semantic_lines.append(f"- {_trim_text(row['text'])}")

    episodic_block = "\n".join(episodic_lines) if episodic_lines else "(无)"
    semantic_block = "\n".join(semantic_lines) if semantic_lines else "(无)"

    user_prompt = (
        "请根据以下一周记录，生成简短摘要，强调稳定偏好、重复行为和重要事件。\n"
        "规则：\n"
        "1) 只输出中文要点列表，每条以- 开头；\n"
        "2) 不要编造；\n"
        "3) 4-8 条即可。\n\n"
        f"用户ID：{user_id}\n"
        f"时间范围：{start_iso} ~ {end_iso}\n\n"
        "Episodic 记录：\n"
        f"{episodic_block}\n\n"
        "Semantic 事实：\n"
        f"{semantic_block}\n"
    )

    return user_prompt


def _rebuild_user_index(user_id):
    try:
        _collection.delete(where={"user_id": user_id})
    except Exception:
        pass

    start_iso = "0000-01-01T00:00:00Z"
    end_iso = "9999-12-31T23:59:59Z"
    episodic_rows, semantic_rows = db.get_memory_range(user_id, start_iso, end_iso)

    for row in episodic_rows:
        chunks = _chunk_text(row["text"], settings.chunk_size, settings.chunk_overlap)
        if not chunks:
            continue
        try:
            chunk_embeddings = llm.embed_texts(chunks)
        except llm.LLMError:
            continue
        ids = [uuid.uuid4().hex for _ in chunks]
        metadatas = [
            {
                "user_id": user_id,
                "type": "episodic",
                "event_id": row["id"],
                "source": row["source"],
                "created_at": row["created_at"],
                "chunk_index": idx,
            }
            for idx in range(len(chunks))
        ]
        _collection.add(
            ids=ids, documents=chunks, embeddings=chunk_embeddings, metadatas=metadatas
        )

    semantic_texts = [row["text"] for row in semantic_rows]
    if semantic_texts:
        try:
            semantic_embeddings = llm.embed_texts(semantic_texts)
        except llm.LLMError:
            semantic_embeddings = None

        if semantic_embeddings:
            ids = [uuid.uuid4().hex for _ in semantic_texts]
            metadatas = [
                {
                    "user_id": user_id,
                    "type": "semantic",
                    "source": row["source"],
                    "created_at": row["created_at"],
                    "fact_index": idx,
                }
                for idx, row in enumerate(semantic_rows)
            ]
            _collection.add(
                ids=ids,
                documents=semantic_texts,
                embeddings=semantic_embeddings,
                metadatas=metadatas,
            )


def run_weekly_summaries():
    start_dt, end_dt, period_key = _week_range_utc()
    start_iso = start_dt.isoformat() + "Z"
    end_iso = end_dt.isoformat() + "Z"

    user_ids = db.get_active_user_ids()
    if not user_ids:
        return

    for user_id in user_ids:
        if db.summary_exists(user_id, period_key):
            continue

        episodic_rows, semantic_rows = db.get_memory_range(
            user_id, start_iso, end_iso
        )

        episodic_count = len(episodic_rows)
        semantic_count = len(semantic_rows)
        total_count = episodic_count + semantic_count

        if total_count < settings.summary_min_items:
            continue

        if settings.summary_max_items > 0 and total_count > settings.summary_max_items:
            half = max(1, settings.summary_max_items // 2)
            episodic_rows = episodic_rows[-half:]
            semantic_rows = semantic_rows[-half:]

        prompt = _build_summary_prompt(
            user_id, start_iso, end_iso, episodic_rows, semantic_rows
        )

        system_msg = "你是用户记忆整理助手，请输出简洁摘要。"
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": prompt},
        ]

        provider = settings.summary_provider
        try:
            if provider == "ollama":
                summary_text = llm.ollama_chat(
                    prompt, system=system_msg, temperature=0.2
                ).strip()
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

                summary_text = llm.openai_compat_chat(
                    base_url,
                    api_key,
                    model,
                    messages,
                    temperature=0.2,
                    timeout=timeout,
                ).strip()
            else:
                continue
        except llm.LLMError:
            continue

        if not summary_text:
            continue

        db.insert_summary(
            user_id=user_id,
            period="weekly",
            period_key=period_key,
            range_start=start_iso,
            range_end=end_iso,
            summary_text=summary_text,
            episodic_count=episodic_count,
            semantic_count=semantic_count,
        )

        db.archive_memory_range(user_id, start_iso, end_iso)
        _rebuild_user_index(user_id)


def _summary_worker():
    while True:
        try:
            run_weekly_summaries()
        except Exception:
            pass
        time.sleep(settings.summary_check_interval_seconds)


def start_summary_scheduler():
    if not settings.summary_enabled:
        return
    if settings.summary_period.lower() != "weekly":
        return
    thread = threading.Thread(target=_summary_worker, daemon=True)
    thread.start()
