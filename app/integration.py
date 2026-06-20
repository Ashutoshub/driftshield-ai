import requests

def get_weather(base_url: str) -> dict:
    """
    Fetches weather data from the external weather API and maps the payload
    to the internal application representation.
    """
    url = f"{base_url}/api/external/weather"
    response = requests.get(url, timeout=5)
    response.raise_for_status()
    data = response.json()
    
    # Original field mapping. This will fail under API schema drift.
    # Updated mapping according to the new API specification (Version 2.0.0)
    return {
        "celsius": data["temperature"]["celsius"],
        "summary": data["weather_status"],
        "humidity_percent": data["humidity_percent"]
    }