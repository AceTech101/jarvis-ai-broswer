"""Spotify search and recommendations via Spotify Web API (no Premium needed)."""

import logging
import time
import urllib.request
import urllib.parse
import json
import base64

log = logging.getLogger(__name__)

# Module-level token cache
_token_cache = {"token": None, "expires_at": 0}


def _get_token(client_id: str, client_secret: str) -> str | None:
    """Get a Spotify API token using client credentials flow."""
    now = time.time()
    if _token_cache["token"] and now < _token_cache["expires_at"]:
        return _token_cache["token"]

    try:
        credentials = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
        data = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode()
        req = urllib.request.Request(
            "https://accounts.spotify.com/api/token",
            data=data,
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read().decode())
        _token_cache["token"] = result["access_token"]
        _token_cache["expires_at"] = now + result.get("expires_in", 3600) - 60
        return _token_cache["token"]
    except Exception as e:
        log.error("Spotify auth failed: %s", e)
        return None


def _api_get(endpoint: str, params: dict, token: str) -> dict | None:
    """Make a GET request to the Spotify API."""
    try:
        query = urllib.parse.urlencode(params)
        url = f"https://api.spotify.com/v1/{endpoint}?{query}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        log.error("Spotify API error: %s", e)
        return None


def search_spotify(client_id: str, client_secret: str, query: str, search_type: str = "track", limit: int = 5) -> dict:
    """Search Spotify for tracks, artists, or albums."""
    token = _get_token(client_id, client_secret)
    if not token:
        return {"error": "Failed to authenticate with Spotify"}

    result = _api_get("search", {"q": query, "type": search_type, "limit": limit}, token)
    if not result:
        return {"error": "Spotify search failed"}

    items = []
    type_key = search_type + "s"
    if type_key in result and "items" in result[type_key]:
        for item in result[type_key]["items"]:
            entry = {"name": item.get("name", ""), "url": item.get("external_urls", {}).get("spotify", "")}
            if search_type == "track":
                artists = ", ".join(a["name"] for a in item.get("artists", []))
                album = item.get("album", {}).get("name", "")
                entry["artist"] = artists
                entry["album"] = album
            elif search_type == "artist":
                entry["genres"] = item.get("genres", [])[:3]
                entry["followers"] = item.get("followers", {}).get("total", 0)
            elif search_type == "album":
                artists = ", ".join(a["name"] for a in item.get("artists", []))
                entry["artist"] = artists
                entry["release_date"] = item.get("release_date", "")
            items.append(entry)

    return {"query": query, "type": search_type, "results": items}


def get_recommendations(client_id: str, client_secret: str, seed_query: str, limit: int = 5) -> dict:
    """Get song recommendations based on a search query (finds seed track first)."""
    token = _get_token(client_id, client_secret)
    if not token:
        return {"error": "Failed to authenticate with Spotify"}

    # First find a seed track
    search_result = _api_get("search", {"q": seed_query, "type": "track", "limit": 1}, token)
    if not search_result or not search_result.get("tracks", {}).get("items"):
        return {"error": f"Couldn't find a track matching '{seed_query}'"}

    seed_track_id = search_result["tracks"]["items"][0]["id"]
    seed_name = search_result["tracks"]["items"][0]["name"]

    # Get recommendations
    recs = _api_get("recommendations", {"seed_tracks": seed_track_id, "limit": limit}, token)
    if not recs or "tracks" not in recs:
        return {"error": "Failed to get recommendations"}

    tracks = []
    for t in recs["tracks"]:
        artists = ", ".join(a["name"] for a in t.get("artists", []))
        tracks.append({
            "name": t["name"],
            "artist": artists,
            "url": t.get("external_urls", {}).get("spotify", ""),
        })

    return {"seed": seed_name, "recommendations": tracks}
