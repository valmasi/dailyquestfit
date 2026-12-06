"""One-time YouTube sign-in. Opens Google in your browser; you pick THIS channel and approve.
Uses the same Google Cloud OAuth client as Plainly AI Daily (secrets/client_secret*.json, copied from ai-daily/secrets)
and writes YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN and YT_CHANNEL_ID to .env.
Scopes: upload, manage (captions, status) and read-only analytics (for the daily learning step)."""
import http.server, json, pathlib, secrets, sys, urllib.parse, webbrowser
import requests
R = pathlib.Path(__file__).resolve().parent.parent
cs = sorted((R / "secrets").glob("client_secret*.json")) or sorted((R.parent / "ai-daily/secrets").glob("client_secret*.json"))
if not cs: sys.exit("No OAuth client found: put the client_secret JSON (Desktop app type) in secrets/.")
c = json.loads(cs[-1].read_text()).get("installed") or sys.exit("The OAuth client must be of type 'Desktop app'.")
state, got = secrets.token_urlsafe(16), {}
NAME = next((a for a in sys.argv[1:] if not a.startswith("--")), "Daily Quest Fit (@DailyQuestFit)")


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        if q.get("state") == state: got.update(q)
        self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers()
        self.wfile.write(b"<h2>Done. You can close this tab.</h2>")
    def log_message(self, *a): pass


s = http.server.HTTPServer(("127.0.0.1", 0), H)
redir = f"http://127.0.0.1:{s.server_port}"
scope = " ".join("https://www.googleapis.com/auth/" + x for x in ("youtube.upload", "youtube.force-ssl", "yt-analytics.readonly"))
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(dict(client_id=c["client_id"], redirect_uri=redir, response_type="code",
      scope=scope, access_type="offline", prompt="consent select_account", state=state))
print(f"Opening Google sign-in. When it asks which channel, choose {NAME.upper()}.\n", url)
webbrowser.open(url) if "--no-browser" not in sys.argv else None
while not got: s.handle_request()
if "error" in got: sys.exit("Google said: " + got["error"])
t = requests.post("https://oauth2.googleapis.com/token", data=dict(code=got["code"], client_id=c["client_id"], client_secret=c["client_secret"],
                  redirect_uri=redir, grant_type="authorization_code"), timeout=30).json()
if "refresh_token" not in t: sys.exit(f"No refresh token returned: {t.get('error_description', t.get('error'))}")
ch = requests.get("https://www.googleapis.com/youtube/v3/channels", params=dict(part="snippet", mine="true"),
                  headers={"Authorization": "Bearer " + t["access_token"]}, timeout=30).json().get("items", [])
if not ch: sys.exit("That account has no YouTube channel. Create it, then run this again and pick it.")
taken = {"UCpnW9SsE-JPBW6xi2JhAZ6w": "Plainly AI Daily", "UChjckA-hcn-GK0OM8ELo9eQ": "X-Ray Atlas", "UCk_gp_ouSa5iFwwiuoj5NsQ": "No Friction No Fire",
         "UCvrbCc55lLycfVwQuMDwZ_w": "Nietzsche With a Hammer", "UCLLFxMaO_pVn4japr7nG37A": "What Hides Inside"}
if ch[0]["id"] in taken: sys.exit(f"That was {taken[ch[0]['id']]}, not the new channel. Nothing saved. Run again and choose the new channel.")
env = R / ".env"
lines = env.read_text().splitlines() if env.exists() else []
want = next((l.split("=", 1)[1].strip() for l in lines if l.startswith("YT_CHANNEL_ID=")), "")
if want.startswith("UC") and ch[0]["id"] != want: sys.exit(f"That was '{ch[0]['snippet']['title']}', not {want}. Nothing saved.")
keep = [l for l in lines if not l.startswith("YT_")]
env.write_text("\n".join(keep + [f"YT_CLIENT_ID={c['client_id']}", f"YT_CLIENT_SECRET={c['client_secret']}",
                                 f"YT_REFRESH_TOKEN={t['refresh_token']}", f"YT_CHANNEL_ID={ch[0]['id']}"]) + "\n")
print(f"\nConnected to: {ch[0]['snippet']['title']} ({ch[0]['id']}). Saved to .env")
