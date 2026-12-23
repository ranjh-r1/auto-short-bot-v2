"""Ek baar chalao (phone/PC) refresh token ke liye. client_secret.json (Desktop app) chahiye."""
import json
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import requests

cfg = json.load(open("client_secret.json"))["installed"]
redirect, state, got = "http://127.0.0.1:8765", secrets.token_urlsafe(16), {}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        q = parse_qs(urlparse(self.path).query)
        if q.get("state") == [state] and "code" in q:
            got["code"] = q["code"][0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Done. Terminal me wapas jao.")

    def log_message(self, *args):
        pass


server = HTTPServer(("127.0.0.1", 8765), Handler)
print("Ye link browser me kholo:\n")
print("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
    "client_id": cfg["client_id"], "redirect_uri": redirect, "response_type": "code",
    "scope": "https://www.googleapis.com/auth/youtube.upload",
    "access_type": "offline", "prompt": "consent", "state": state}))
while "code" not in got:
    server.handle_request()
r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
    "code": got["code"], "client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
    "redirect_uri": redirect, "grant_type": "authorization_code"})
r.raise_for_status()
print("\nYT_CLIENT_ID     =", cfg["client_id"])
print("YT_CLIENT_SECRET =", cfg["client_secret"])
print("YT_REFRESH_TOKEN =", r.json()["refresh_token"])
print("\nGitHub Secrets me daalo. Kisi ko share mat karo.")
