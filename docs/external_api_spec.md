# Weather External API Reference

This document specifies the response payload schema for the external weather API.

## Version 2.0.0 (Current)

The payload structure has been updated to use nested objects for temperature information and rename status/humidity fields for clarity.

### Endpoint
`GET /api/external/weather`

### Response Payload Structure (JSON)
```json
{
  "temperature": {
    "celsius": float
  },
  "weather_status": string,
  "humidity_percent": integer
}
```

### Field Mappings
- `temperature.celsius`: The current temperature in degrees Celsius (replacing `temp_c`).
- `weather_status`: The weather conditions summary, e.g., "Sunny", "Rainy" (replacing `condition`).
- `humidity_percent`: The relative humidity percentage (replacing `humidity`).
