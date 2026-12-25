import os
import json
import importlib.util
from pathlib import Path
import logging
import traceback
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
import importlib
import app.integration as integration_module

app = FastAPI(title="DriftShield AI Mock Server")

# Configure logger to save error logs
os.makedirs("logs", exist_ok=True)
logger = logging.getLogger("driftshield")
logger.setLevel(logging.ERROR)
file_handler = logging.FileHandler("logs/error.log", encoding="utf-8")
formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

INDEX_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")

@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def index():
    """Landing page for the public demo URL."""
    return FileResponse(INDEX_PATH, media_type="text/html")

@app.get("/api/external/weather")
def external_weather():
    """
    Mock external API. Returns original schema (v1) by default, or drifted schema (v2)
    if 'state.json' specifies drifted=True.
    """
    drifted = False
    if os.path.exists("state.json"):
        try:
            with open("state.json", "r") as f:
                state = json.load(f)
                drifted = state.get("drifted", False)
        except Exception:
            pass

    if drifted:
        # Schema v2 (Drifted payload structure)
        return {
            "temperature": {
                "celsius": 22.5
            },
            "weather_status": "Sunny",
            "humidity_percent": 60
        }
    else:
        # Schema v1 (Original payload structure)
        return {
            "temp_c": 22.5,
            "condition": "Sunny",
            "humidity": 60
        }

@app.get("/app/weather")
def get_app_weather(request: Request):
    """
    Internal application endpoint. Uses integration.py to fetch and format weather details.
    """
    base_url = str(request.base_url).rstrip("/")
    try:
        # Python can reuse old bytecode if a patch lands within the same second
        # and leaves the file the same size, so clear it before reloading.
        Path(importlib.util.cache_from_source(integration_module.__file__)).unlink(missing_ok=True)
        importlib.reload(integration_module)
        data = integration_module.get_weather(base_url)
        return {"status": "success", "data": data}
    except Exception as e:
        error_msg = f"Exception in get_app_weather: {str(e)}\n{traceback.format_exc()}"
        logger.error(error_msg)
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": str(e), "traceback": traceback.format_exc()}
        )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
