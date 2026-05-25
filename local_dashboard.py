import hashlib
import hmac
import json
import os
import time
from http import cookies
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from strategy_engine import DEFAULT_TICKERS, DEFAULT_UNIVERSE, run_backtest


ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = ROOT / "output" / "latest_result.json"
COOKIE_NAME = "strategy_dashboard_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 7


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        if self.path in ["/", ""]:
            self.redirect("/web/index.html" if self.is_authenticated() else "/login")
            return

        if self.path.startswith("/login"):
            self.write_html(login_page())
            return

        if self.path == "/api/session":
            self.write_json({"authenticated": self.is_authenticated()})
            return

        if self.path.startswith("/web/") or self.path.startswith("/output/") or self.path.startswith("/data/"):
            if not self.is_authenticated():
                self.redirect("/login")
                return

        super().do_GET()

    def do_POST(self):
        if self.path == "/api/login":
            self.handle_login()
            return

        if self.path == "/api/logout":
            self.handle_logout()
            return

        if self.path != "/api/run":
            self.send_error(404, "Not found")
            return

        if not self.is_authenticated():
            self.write_json({"ok": False, "error": "Not authenticated"}, status=401)
            return

        try:
            payload = self.read_json_body()
            mode = payload.get("mode", "sample")
            source = "yfinance" if mode == "yfinance" else "sample"
            use_screener = mode == "screen"
            tickers = DEFAULT_UNIVERSE if use_screener else DEFAULT_TICKERS

            result = run_backtest(
                tickers=tickers,
                start=payload.get("start", "2023-05-01"),
                end=payload.get("end", "2026-05-01"),
                cash=float(payload.get("cash", 10000.0)),
                commission=float(payload.get("commission", 2.5)),
                source=source,
                output_path=OUTPUT_PATH,
                use_screener=use_screener,
                top_n=int(payload.get("top", 8)),
            )
            self.write_json({"ok": True, "summary": result["summary"], "tickers": result["tickers"]})
        except Exception as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=500)

    def handle_login(self):
        payload = self.read_post_body()
        supplied = payload.get("password", [""])[0]
        expected = dashboard_password()

        if hmac.compare_digest(supplied, expected):
            token = make_session_token()
            self.send_response(302)
            self.send_header("Location", "/web/index.html")
            self.send_header("Set-Cookie", make_cookie_header(token))
            self.end_headers()
            return

        self.write_html(login_page("密码错误，请重新输入。"), status=401)

    def handle_logout(self):
        self.send_response(302)
        self.send_header("Location", "/login")
        self.send_header("Set-Cookie", f"{COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")
        self.end_headers()

    def is_authenticated(self):
        raw_cookie = self.headers.get("Cookie", "")
        jar = cookies.SimpleCookie(raw_cookie)
        if COOKIE_NAME not in jar:
            return False
        return verify_session_token(jar[COOKIE_NAME].value)

    def read_json_body(self):
        raw = self.read_raw_body()
        return json.loads(raw) if raw.strip() else {}

    def read_post_body(self):
        raw = self.read_raw_body()
        return parse_qs(raw)

    def read_raw_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return ""
        return self.rfile.read(length).decode("utf-8")

    def write_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def write_html(self, html, status=200):
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.end_headers()


def dashboard_password():
    return os.environ.get("DASHBOARD_PASSWORD", "changeme")


def dashboard_secret():
    return os.environ.get("DASHBOARD_SECRET", dashboard_password())


def make_session_token():
    issued_at = str(int(time.time()))
    signature = sign_value(issued_at)
    return f"{issued_at}.{signature}"


def verify_session_token(token):
    try:
        issued_at, signature = token.split(".", 1)
        timestamp = int(issued_at)
    except ValueError:
        return False

    if time.time() - timestamp > SESSION_MAX_AGE:
        return False

    return hmac.compare_digest(signature, sign_value(issued_at))


def sign_value(value):
    return hmac.new(dashboard_secret().encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def make_cookie_header(token):
    secure = "; Secure" if os.environ.get("RENDER") else ""
    return f"{COOKIE_NAME}={token}; Path=/; Max-Age={SESSION_MAX_AGE}; HttpOnly; SameSite=Lax{secure}"


def login_page(error=""):
    error_html = f'<div class="error">{error}</div>' if error else ""
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>策略看板登录</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      font-family: Arial, "Microsoft YaHei", sans-serif;
      background: #101418;
      color: #eef3f6;
    }}
    .login {{
      width: min(420px, calc(100vw - 32px));
      background: #171d23;
      border: 1px solid #2b3540;
      border-radius: 8px;
      padding: 26px;
    }}
    h1 {{ margin: 0 0 8px; font-size: 24px; }}
    p {{ margin: 0 0 22px; color: #8fa0ad; line-height: 1.5; }}
    label {{ display: grid; gap: 8px; color: #8fa0ad; font-size: 13px; }}
    input {{
      min-height: 42px;
      border-radius: 6px;
      border: 1px solid #2b3540;
      background: #1d252d;
      color: #eef3f6;
      padding: 0 12px;
      font-size: 16px;
    }}
    button {{
      width: 100%;
      margin-top: 16px;
      min-height: 42px;
      border: 0;
      border-radius: 6px;
      background: #66a6ff;
      color: #07111d;
      font-weight: 700;
      cursor: pointer;
    }}
    .error {{
      margin-bottom: 14px;
      color: #ff5f6d;
      font-size: 13px;
    }}
  </style>
</head>
<body>
  <form class="login" method="post" action="/api/login">
    <h1>美股策略看板</h1>
    <p>请输入登录密码后继续。</p>
    {error_html}
    <label>登录密码
      <input type="password" name="password" autofocus required>
    </label>
    <button type="submit">登录</button>
  </form>
</body>
</html>"""


def main():
    port = int(os.environ.get("PORT", "8766"))
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    server = ThreadingHTTPServer((host, port), DashboardHandler)
    print("Strategy dashboard server running:")
    print(f"http://127.0.0.1:{port}/web/index.html")
    if dashboard_password() == "changeme":
        print("Warning: using default password 'changeme'. Set DASHBOARD_PASSWORD before deploying.")
    server.serve_forever()


if __name__ == "__main__":
    main()
