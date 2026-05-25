import os
from pathlib import Path

from flask import Flask, jsonify, redirect, render_template_string, request, send_from_directory, session

from strategy_engine import DEFAULT_TICKERS, DEFAULT_UNIVERSE, run_backtest


ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = ROOT / "output" / "latest_result.json"

app = Flask(__name__)
app.secret_key = os.environ.get("DASHBOARD_SECRET", os.environ.get("DASHBOARD_PASSWORD", "changeme"))


LOGIN_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>策略看板登录</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      font-family: Arial, "Microsoft YaHei", sans-serif;
      background: #101418;
      color: #eef3f6;
    }
    .login {
      width: min(420px, calc(100vw - 32px));
      background: #171d23;
      border: 1px solid #2b3540;
      border-radius: 8px;
      padding: 26px;
    }
    h1 { margin: 0 0 8px; font-size: 24px; }
    p { margin: 0 0 22px; color: #8fa0ad; line-height: 1.5; }
    label { display: grid; gap: 8px; color: #8fa0ad; font-size: 13px; }
    input {
      min-height: 42px;
      border-radius: 6px;
      border: 1px solid #2b3540;
      background: #1d252d;
      color: #eef3f6;
      padding: 0 12px;
      font-size: 16px;
    }
    button {
      width: 100%;
      margin-top: 16px;
      min-height: 42px;
      border: 0;
      border-radius: 6px;
      background: #66a6ff;
      color: #07111d;
      font-weight: 700;
      cursor: pointer;
    }
    .error {
      margin-bottom: 14px;
      color: #ff5f6d;
      font-size: 13px;
    }
  </style>
</head>
<body>
  <form class="login" method="post" action="/api/login">
    <h1>美股策略看板</h1>
    <p>请输入登录密码后继续。</p>
    {% if error %}<div class="error">{{ error }}</div>{% endif %}
    <label>登录密码
      <input type="password" name="password" autofocus required>
    </label>
    <button type="submit">登录</button>
  </form>
</body>
</html>"""


def dashboard_password():
    return os.environ.get("DASHBOARD_PASSWORD", "changeme")


def is_authenticated():
    return session.get("authenticated") is True


@app.get("/")
def index():
    return redirect("/web/index.html" if is_authenticated() else "/login")


@app.get("/healthz")
def healthz():
    return jsonify({"ok": True})


@app.get("/login")
def login_page():
    return render_template_string(LOGIN_HTML, error="")


@app.post("/api/login")
def login():
    password = request.form.get("password", "")
    if password == dashboard_password():
        session["authenticated"] = True
        return redirect("/web/index.html")
    return render_template_string(LOGIN_HTML, error="密码错误，请重新输入。"), 401


@app.post("/api/logout")
def logout():
    session.clear()
    return redirect("/login")


@app.get("/api/session")
def api_session():
    return jsonify({"authenticated": is_authenticated()})


@app.post("/api/run")
def api_run():
    if not is_authenticated():
        return jsonify({"ok": False, "error": "Not authenticated"}), 401

    try:
        payload = request.get_json(silent=True) or {}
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
        return jsonify({"ok": True, "summary": result["summary"], "tickers": result["tickers"]})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@app.get("/web/<path:filename>")
def web_files(filename):
    if not is_authenticated():
        return redirect("/login")
    return send_from_directory(ROOT / "web", filename)


@app.get("/output/<path:filename>")
def output_files(filename):
    if not is_authenticated():
        return redirect("/login")
    return send_from_directory(ROOT / "output", filename)


@app.get("/data/<path:filename>")
def data_files(filename):
    if not is_authenticated():
        return redirect("/login")
    return send_from_directory(ROOT / "data", filename)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8766"))
    app.run(host="0.0.0.0", port=port)
