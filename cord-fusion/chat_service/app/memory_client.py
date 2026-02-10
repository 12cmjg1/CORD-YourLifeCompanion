import requests

from .config import settings


class MemoryServiceError(Exception):
    pass


def get_profile(user_id):
    try:
        resp = requests.get(
            f"{settings.memory_service_url}/memory/profile",
            params={"user_id": user_id},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("profile", {})
    except requests.RequestException as exc:
        raise MemoryServiceError(str(exc)) from exc


def search_memory(user_id, query, k):
    try:
        resp = requests.post(
            f"{settings.memory_service_url}/memory/search",
            json={"user_id": user_id, "query": query, "k": k},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("results", [])
    except requests.RequestException as exc:
        raise MemoryServiceError(str(exc)) from exc


def get_summaries(user_id, limit=3):
    try:
        resp = requests.get(
            f"{settings.memory_service_url}/memory/summaries",
            params={"user_id": user_id, "limit": limit},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("summaries", [])
    except requests.RequestException as exc:
        raise MemoryServiceError(str(exc)) from exc
