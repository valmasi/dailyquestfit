"""YouTube: upload Shorts and read their numbers. Credentials come from env (see SETUP.md)."""
import datetime as dt, os, time
import requests
from .core import CFG, log

API, UP = "https://www.googleapis.com/youtube/v3", "https://www.googleapis.com/upload/youtube/v3"
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
KEYS = ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
_tok = {"t": None, "exp": 0}


def connected(): return all(os.environ.get(k) for k in KEYS)


def token():
    if _tok["exp"] < time.time() + 120:
        r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data=dict(client_id=os.environ["YT_CLIENT_ID"],
            client_secret=os.environ["YT_CLIENT_SECRET"], refresh_token=os.environ["YT_REFRESH_TOKEN"], grant_type="refresh_token"))
        if r.status_code != 200: raise RuntimeError(f"YouTube sign-in expired or revoked: run scripts/youtube_auth.py again ({r.text[:150]})")
        j = r.json()
        _tok.update(t=j["access_token"], exp=time.time() + j["expires_in"])
    return {"Authorization": "Bearer " + _tok["t"]}


def call(method, url, **kw):
    r = requests.request(method, url, headers={**token(), **kw.pop("headers", {})}, timeout=kw.pop("timeout", 120), **kw)
    if r.status_code >= 300: raise RuntimeError(f"YouTube {r.status_code}: {r.text[:400]}")
    return r


def my_channel():
    it = call("GET", API + "/channels", params=dict(part="snippet", mine="true")).json().get("items", [])
    return (it[0]["id"], it[0]["snippet"]["title"]) if it else (None, None)


def comment(vid, text):
    """Post the channel's own first comment (the episode's question). Needs the youtube.force-ssl scope."""
    body = {"snippet": {"videoId": vid, "topLevelComment": {"snippet": {"textOriginal": text.strip()[:500]}}}}
    return call("POST", API + "/commentThreads", params={"part": "snippet"}, json=body).json().get("id")


def comments(vid, pages=5):
    """Top-level comments AND their replies on a video as [(author_channel_id, text)], oldest first (for the viewer vote
    and the mains count: viewers mostly answer by replying to our first comment)."""
    out, tok = [], None
    who = lambda s: (s.get("authorChannelId") or {}).get("value", s.get("authorDisplayName", ""))
    txt = lambda s: s.get("textOriginal", s.get("textDisplay", ""))
    for _ in range(pages):
        params = dict(part="snippet,replies", videoId=vid, maxResults=100, textFormat="plainText", order="time")
        if tok: params["pageToken"] = tok
        d = call("GET", API + "/commentThreads", params=params).json()
        for t in d.get("items", []):
            s = t["snippet"]["topLevelComment"]["snippet"]
            reps = [r["snippet"] for r in (t.get("replies") or {}).get("comments", [])]
            if t["snippet"].get("totalReplyCount", 0) > len(reps):      # the thread only carries the first few replies
                reps = [r["snippet"] for r in call("GET", API + "/comments", params=dict(part="snippet", parentId=t["id"],
                        maxResults=100, textFormat="plainText")).json().get("items", [])]
            out += [(c.get("publishedAt", ""), who(c), txt(c)) for c in [s] + reps]
        tok = d.get("nextPageToken")
        if not tok: break
    return [(a, t) for _, a, t in sorted(out, key=lambda x: x[0])]


def upload(mp4, meta, public=False, publish_at=None):
    """Upload private. With publish_at (RFC 3339 UTC) YouTube makes it public at that time by itself;
    with public=True it is switched to public once processed. Otherwise it stays private."""
    P = CFG["publish"]
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False, "embeddable": True}
    if publish_at: status["publishAt"] = publish_at
    body = {"snippet": {"title": meta["title"][:100], "description": meta["description"][:4900], "tags": meta["tags"][:15],
            "categoryId": P["category_id"], "defaultLanguage": P["language"], "defaultAudioLanguage": P["language"]}, "status": status}
    size = os.path.getsize(mp4)
    r = call("POST", UP + "/videos", params=dict(uploadType="resumable", part="snippet,status", notifySubscribers="true"), json=body,
             headers={"X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    url, vid, pos, fails = r.headers["Location"], None, 0, 0
    with open(mp4, "rb") as f:
        while vid is None:
            f.seek(pos); data = f.read(16 * 1024 * 1024)
            try:
                r = requests.put(url, data=data, headers={**token(), "Content-Range": f"bytes {pos}-{pos + len(data) - 1}/{size}"}, timeout=600)
                if r.status_code in (200, 201): vid = r.json()["id"]
                elif r.status_code == 308: pos = int(r.headers["Range"].split("-")[1]) + 1 if "Range" in r.headers else 0; fails = 0
                elif r.status_code >= 500: raise requests.ConnectionError(r.text[:200])
                else: raise RuntimeError(f"upload failed {r.status_code}: {r.text[:300]}")
            except (requests.ConnectionError, requests.Timeout):
                fails += 1
                if fails > 6: raise
                time.sleep(2 ** fails)
                q = requests.put(url, headers={**token(), "Content-Range": f"bytes */{size}", "Content-Length": "0"}, timeout=60)
                if q.status_code in (200, 201): vid = q.json()["id"]
                elif "Range" in q.headers: pos = int(q.headers["Range"].split("-")[1]) + 1
    if public:
        for _ in range(60):
            st = call("GET", API + "/videos", params=dict(part="status", id=vid)).json()["items"][0]["status"]["uploadStatus"]
            if st == "processed": break
            if st in ("failed", "rejected", "deleted"): raise RuntimeError(f"YouTube {st} the upload")
            time.sleep(15)
        call("PUT", API + "/videos", params=dict(part="status"), json={"id": vid, "status": {**status, "privacyStatus": "public"}})
    return vid


def series_playlist(title, description=""):
    """The channel's series playlist (found by its exact title, else created public). Shorts in a playlist show a
    playlist chip in the Shorts player, a one-tap path from any quest to the whole series. Needs youtube.force-ssl."""
    tok = None
    for _ in range(10):
        params = dict(part="snippet", mine="true", maxResults=50)
        if tok: params["pageToken"] = tok
        d = call("GET", API + "/playlists", params=params).json()
        for p in d.get("items", []):
            if p["snippet"]["title"].strip() == title.strip(): return p["id"]
        tok = d.get("nextPageToken")
        if not tok: break
    body = {"snippet": {"title": title[:150], "description": description[:5000], "defaultLanguage": CFG["publish"]["language"]},
            "status": {"privacyStatus": "public"}}
    return call("POST", API + "/playlists", params={"part": "snippet,status"}, json=body).json()["id"]


def add_to_playlist(pid, vid):
    """Append a video to the end of a playlist (~50 quota units)."""
    body = {"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}}
    return call("POST", API + "/playlistItems", params={"part": "snippet"}, json=body).json().get("id")


def thumbnail(vid, jpg):
    """Custom thumbnail (the channel must be phone-verified). Shorts use it on the channel page and in search."""
    with open(jpg, "rb") as f:
        r = requests.post(UP + "/thumbnails/set", params={"videoId": vid}, headers={**token(), "Content-Type": "image/jpeg"}, data=f.read(), timeout=120)
    if r.status_code >= 300: log(f"  thumbnail not set ({r.status_code}): {r.text[:200]}"); return False
    return True


def captions(vid, srt_text, lang="en", name="English"):
    """Upload a caption track (SRT). YouTube indexes caption text for search; ~400 quota units."""
    import json as _j
    meta = _j.dumps({"snippet": {"videoId": vid, "language": lang, "name": name, "isDraft": False}})
    b = "dqfcaptionboundary"
    body = (f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
            f"--{b}\r\nContent-Type: application/octet-stream\r\n\r\n{srt_text}\r\n--{b}--").encode("utf8")
    r = requests.post(UP + "/captions", params={"part": "snippet", "uploadType": "multipart"}, data=body, timeout=120,
                      headers={**token(), "Content-Type": f"multipart/related; boundary={b}"})
    if r.status_code >= 300: log(f"  captions not set ({r.status_code}): {r.text[:200]}"); return None
    return r.json().get("id")


def stats(ids):
    """Public counters (views, likes, comments) for up to 50 videos."""
    out = {}
    for i in range(0, len(ids), 50):
        d = call("GET", API + "/videos", params=dict(part="statistics", id=",".join(ids[i:i + 50]))).json()
        for x in d.get("items", []):
            s = x.get("statistics", {})
            out[x["id"]] = {k: int(s.get(k, 0)) for k in ("viewCount", "likeCount", "commentCount")}
    return out


def analytics(ids, start):
    """Watch-time numbers per video from the Analytics API (needs the yt-analytics.readonly scope)."""
    if not ids: return {}
    metrics = "views,engagedViews,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,shares,subscribersGained,comments"
    end = str(dt.date.today())
    for m in (metrics, metrics.replace("engagedViews,", "")):
        try:
            d = call("GET", ANALYTICS, params=dict(ids="channel==MINE", startDate=start, endDate=end, metrics=m, dimensions="video",
                     filters="video==" + ",".join(ids[:200]), maxResults=200, sort="-views")).json()
            cols = [c["name"] for c in d.get("columnHeaders", [])]
            return {row[0]: dict(zip(cols[1:], row[1:])) for row in d.get("rows", [])}
        except RuntimeError as e:
            if "engagedViews" in m: continue
            log(f"  YouTube analytics unavailable: {str(e)[:160]}")
    return {}
