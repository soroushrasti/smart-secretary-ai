"""External doctor-directory adapter (e.g. Iranian booking sites such as Paziresh24).

The endpoint is configured through EXTERNAL_DIRECTORY_URL, a URL template with {query} and {city}
placeholders. The response parser is deliberately tolerant about key names. When the URL is empty
the capability is disabled and the agent is told so. Results are informational only: they cannot be
booked through our scheduler, the agent may only point the user to them.
"""
import httpx
from urllib.parse import quote
from app.core.config import settings

def _first(d: dict, *keys, default=""):
    for k in keys:
        if d.get(k) not in (None, ""):
            return d[k]
    return default

def _items(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for k in ("results", "data", "items", "doctors", "search_result"):
            v = payload.get(k)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                inner = _items(v)
                if inner:
                    return inner
    return []

def parse_directory(payload, limit: int = 5) -> list[dict]:
    out = []
    for it in _items(payload)[:limit]:
        if not isinstance(it, dict):
            continue
        name = _first(it, "name", "full_name", "display_name", "title")
        if not name:
            continue
        out.append({"name": str(name),
                    "specialty": str(_first(it, "specialty", "expertise", "speciality", "group_expertise")),
                    "city": str(_first(it, "city", "city_name")),
                    "url": str(_first(it, "url", "link", "profile_url", "slug")),
                    "next_available": str(_first(it, "next_available", "first_free_time", "nearest_time"))})
    return out

async def search_external(query: str, city: str = "") -> dict:
    if not settings.EXTERNAL_DIRECTORY_URL:
        return {"enabled": False, "results": [], "note": "External directory is not configured."}
    url = settings.EXTERNAL_DIRECTORY_URL.replace("{query}", quote(query)).replace("{city}", quote(city))
    headers = {"Authorization": f"Bearer {settings.EXTERNAL_DIRECTORY_API_KEY}"} if settings.EXTERNAL_DIRECTORY_API_KEY else {}
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as c:
            r = await c.get(url, headers=headers)
            r.raise_for_status()
            return {"enabled": True, "results": parse_directory(r.json())}
    except Exception as exc:
        return {"enabled": True, "results": [], "error": type(exc).__name__}
