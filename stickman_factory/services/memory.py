"""Optional Redis memory of recent video titles. Skipped unless REDIS_URL is set."""
import os

KEY = "stickman:titles"


def _client():
    url = os.getenv("REDIS_URL", "").strip()
    if not url:
        return None
    import redis

    return redis.from_url(url, decode_responses=True, socket_timeout=10)


def recent_titles() -> list:
    try:
        client = _client()
        return client.lrange(KEY, 0, 19) if client else []
    except Exception as exc:
        print(f"Redis read skipped: {exc}")
        return []


def remember_title(title: str) -> None:
    try:
        client = _client()
        if client and title:
            client.lpush(KEY, title)
            client.ltrim(KEY, 0, 49)
    except Exception as exc:
        print(f"Redis write skipped: {exc}")
