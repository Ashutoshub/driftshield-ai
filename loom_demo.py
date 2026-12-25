"""DriftShield demo: patches that look right but fail the mock server.

Run from the project folder:  python loom_demo.py
Press Enter to move between steps. No Gemini key is needed.

Patches 1 and 2 are written by hand. Patch 3 makes the same field changes as
the Gemini run saved in patch_report.json. All three go through the real check in agent/remediation_agent.py.
Your project files are put back when the demo ends.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import time

import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
from agent import remediation_agent as agent

BASE = "http://127.0.0.1:8000"
TOUCHED = ["app/integration.py", "state.json", "logs/error.log", "patch_report.json"]

TEMPLATE = '''import requests

def get_weather(base_url: str) -> dict:
    url = f"{base_url}/api/external/weather"
    response = requests.get(url, timeout=5)
    response.raise_for_status()
    data = response.json()

    return {
        "celsius": %s,
        "summary": %s,
        "humidity_percent": %s
    }
'''
ORIGINAL = TEMPLATE % ('data["temp_c"]', 'data["condition"]', 'data["humidity"]')
LOOKS_RIGHT = TEMPLATE % ('data["temperature"]["celsius"]', 'data["condition"]', 'data["humidity"]')
NO_CRASH = TEMPLATE % ('data.get("temp_c")', 'data.get("condition")', 'data.get("humidity")')
FULL_FIX = TEMPLATE % ('data["temperature"]["celsius"]', 'data["weather_status"]', 'data["humidity_percent"]')


def step(title):
    input("\n[Enter] ")
    print("\n" + "=" * 64 + "\n" + title + "\n" + "=" * 64)


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def show(path):
    res = requests.get(BASE + path, timeout=5)
    body = res.json()
    body.pop("traceback", None)
    print(f"GET {path} -> {res.status_code}\n{json.dumps(body, indent=2)}")


def check_patch(code):
    """Run the real agent with this patch in place of the Gemini call."""
    agent.call_gemini = lambda prompt: code
    os.environ.setdefault("GEMINI_API_KEY", "not-used-in-this-demo")
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            agent.main()
        except SystemExit:
            pass
    with open("patch_report.json", encoding="utf-8") as f:
        report = json.load(f)
    print(report["diff"])
    input("\n[Enter to run the check] ")
    print(report["test_runner_output"].replace("\\n", "\n"))
    print(f"\n>>> test_result: {report['test_result'].upper()}")


def main():
    try:
        requests.get(BASE, timeout=1)
        sys.exit("Something is already running on port 8000. Close it and try again.")
    except requests.ConnectionError:
        pass

    saved = {}
    for path in TOUCHED:
        if os.path.exists(path):
            with open(path, "rb") as f:
                saved[path] = f.read()

    server = None
    try:
        write("app/integration.py", ORIGINAL)
        write("state.json", '{"drifted": false}')
        write("logs/error.log", "")
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8000"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            try:
                requests.get(BASE + "/api/external/weather", timeout=1)
                break
            except requests.RequestException:
                time.sleep(0.5)
        else:
            sys.exit("The server did not start. Run: pip install -r requirements.txt")

        print("DriftShield demo ready.")
        step("1. The API changed its fields, and the client broke")
        write("state.json", '{"drifted": true}')
        show("/api/external/weather")
        print()
        show("/app/weather")

        step("2. A patch that looks right (written by hand for this demo)")
        check_patch(LOOKS_RIGHT)

        step("3. A patch that stops the crash (also written by hand)")
        check_patch(NO_CRASH)

        step("4. The full patch (same field changes as the saved Gemini run)")
        check_patch(FULL_FIX)
        input("\n[Enter to finish] ")
    finally:
        if server:
            server.terminate()
            server.wait()
        for path in TOUCHED:
            if path in saved:
                with open(path, "wb") as f:
                    f.write(saved[path])
            elif os.path.exists(path):
                os.remove(path)


if __name__ == "__main__":
    main()
