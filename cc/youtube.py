"""YouTube Shorts through the official, free YouTube Data and Analytics APIs.

Needs three repository secrets: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
(run scripts/get_youtube_token.py once on your computer to get the refresh token).
The default API quota allows roughly 6 uploads a day; this project uses 2 to 4.
"""
from __future__ import annotations

import os
from datetime import date

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def configured() -> bool:
    return all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def _creds():
    from google.oauth2.credentials import Credentials

    return Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
        scopes=SCOPES,
    )


def _service(name: str, version: str):
    from googleapiclient.discovery import build

    return build(name, version, credentials=_creds(), cache_discovery=False)


def upload(video_path: str, title: str, description: str, privacy: str = "public") -> str:
    from googleapiclient.http import MediaFileUpload

    yt = _service("youtube", "v3")
    title = title.strip()
    if "#shorts" not in title.lower():
        title = f"{title[:90]} #shorts"
    body = {
        "snippet": {"title": title[:100], "description": description[:4900], "categoryId": "26"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(video_path, mimetype="video/mp4", resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


def stats(video_ids: list[str]) -> dict[str, dict]:
    """views, likes, comments per video (Data API), plus average % watched when Analytics allows."""
    if not video_ids:
        return {}
    yt = _service("youtube", "v3")
    out: dict[str, dict] = {}
    for i in range(0, len(video_ids), 50):
        resp = yt.videos().list(part="statistics", id=",".join(video_ids[i:i + 50])).execute()
        for item in resp.get("items", []):
            s = item.get("statistics", {})
            out[item["id"]] = {
                "views": s.get("viewCount", "0"),
                "likes": s.get("likeCount", ""),
                "comments": s.get("commentCount", ""),
            }
    try:
        ya = _service("youtubeAnalytics", "v2")
        resp = ya.reports().query(
            ids="channel==MINE", startDate="2020-01-01", endDate=date.today().isoformat(),
            metrics="averageViewPercentage,shares", dimensions="video",
            filters="video==" + ",".join(video_ids[:200]),
        ).execute()
        for vid, pct, shares in resp.get("rows", []):
            if vid in out:
                out[vid]["avg_watch_pct"] = f"{pct:.1f}"
                out[vid]["shares"] = str(int(shares))
    except Exception as e:  # analytics data lags 1-2 days and needs the analytics scope
        print(f"[youtube] analytics unavailable: {e}")
    return out
