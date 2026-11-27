# RainWise

RainWise is a responsive water-conservation project built with Flask, SQLite, HTML, CSS and JavaScript. It includes a rainfall harvesting estimate, transparent rule-based recommendations, a clearly labelled simulated tank monitor, a sample-data rainfall chart, community building estimates, user accounts and an ESP32 sensor API.

The project is an ideathon/student prototype. Community values and rainfall chart values are sample data; simulator readings are never presented as hardware readings. Calculator and recharge values are estimates, not engineering advice.

## Run locally

Requires Python 3.10 or newer.

### Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Before running, edit `.env` and set unique random values for `FLASK_SECRET_KEY` and `SENSOR_API_TOKEN`. A secret can be generated with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Run the app:

```powershell
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). SQLite tables are created automatically in `rainwise.db` on first run. The database path can be changed with `RAINWISE_DATABASE`.

To run the tests:

```powershell
python -m unittest discover -s tests -v
```

## Features and API

| Route | Purpose |
| --- | --- |
| `POST /api/calculator` | Validate a rooftop estimate and return results plus rule-based guidance |
| `POST /api/auth/register` | Create an account with a Werkzeug password hash |
| `POST /api/auth/login` | Start a signed, HTTP-only session |
| `POST /api/auth/logout` | Clear the current session |
| `GET /api/auth/me` | Read the current profile |
| `PATCH /api/auth/profile` | Update the signed-in user's name |
| `GET /api/buildings` / `POST /api/buildings` | Read sample + saved community building estimates, or add one |
| `GET /api/dashboard` | Read clearly labelled community summary data |
| `GET /api/sensor/latest` | Get latest hardware reading; the browser simulates readings if none exist |
| `POST /api/sensor/readings` | Accept a token-protected sensor reading |
| `GET /api/weather` | Return demo series or a configured RainWise-compatible provider response |
| `POST /api/contact` | Validate and persist a project contact message |
| `GET /api/health` | Basic service health check |

Calculator formula: `rainfall in mm × roof area in m² × runoff coefficient = estimated litres`. For practical design, apply locally appropriate allowances for first flush, losses, rainfall distribution, demand, water quality and regulatory requirements. The displayed potential recharge is overflow opportunity only; it does not establish that recharge is feasible.

## Weather provider configuration

Without both `WEATHER_API_URL` and `WEATHER_API_KEY`, `/api/weather` returns sample series and the interface identifies them as demo data. To use a provider, configure those variables plus optional `WEATHER_LATITUDE` and `WEATHER_LONGITUDE`. The configured URL receives `lat`, `lon` and `appid` query parameters. It must return JSON in this shape:

```json
{
  "series": {
    "daily": { "title": "Daily rainfall", "labels": ["Mon"], "values": [4.2] },
    "weekly": { "title": "Weekly rainfall", "labels": ["Week 1"], "values": [32.5] },
    "monthly": { "title": "Monthly rainfall", "labels": ["Jan"], "values": [75.1] }
  }
}
```

Values are millimetres. Keep provider credentials server-side; never put the API key in browser code. The provider adapter validates the response shape and returns a visible error instead of silently substituting demo figures on provider failure.

## Connect an ESP32

1. Use an ESP32 with an ultrasonic sensor such as an HC-SR04. Power the sensor according to its specifications; an HC-SR04's 5 V Echo output must be reduced to a safe 3.3 V level before connecting to an ESP32 GPIO.
2. Set `SENSOR_API_TOKEN` on the Flask host. The server requires it and checks the `X-Device-Token` header.
3. Copy `iot/rainwise_secrets.example.h` to `iot/rainwise_secrets.h`, then set the Wi-Fi credentials, deployed HTTPS host, API token, tank dimensions/capacity and server root CA certificate. Keep the real secrets file private.
4. Open `iot/esp32_rainwise.ino` in Arduino IDE, install the ESP32 Arduino core, select the board and upload.
5. The device measures water depth from the tank bottom and posts `level_cm`, `tank_height_cm`, `tank_capacity_liters`, and `device_id` to `POST /api/sensor/readings`. The dashboard polls `/api/sensor/latest` every five seconds and labels server readings `LIVE MODE · HARDWARE`.

The sketch uses TLS certificate validation. Do not remove certificate validation or expose the development Flask server directly to the internet. Ultrasonic readings can be affected by condensation, turbulence, obstructions and tank geometry; calibrate and independently verify the installation.

Example request:

```powershell
$headers = @{ "X-Device-Token" = "your-configured-device-token" }
$body = @{ level_cm = 92; tank_height_cm = 180; tank_capacity_liters = 1000; device_id = "roof-tank-01" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/sensor/readings -Headers $headers -ContentType "application/json" -Body $body
```

## Deploy

Deploy the Flask WSGI application as `app:app` behind a production WSGI server and HTTPS reverse proxy/platform. On Windows, after installing requirements, start Waitress with `waitress-serve --listen=127.0.0.1:5000 app:app`. On Linux, use a production server such as Gunicorn. Set `FLASK_SECRET_KEY`, `SENSOR_API_TOKEN`, `COOKIE_SECURE=true`, and an appropriate persistent `RAINWISE_DATABASE` path in the deployment environment. Do not deploy the example secrets or Flask development server. Back up the SQLite database and restrict its filesystem permissions. For multi-instance or high-volume production, move persistence to a managed database and consider request rate limiting, CSRF defenses for any expanded browser-cookie API, monitoring and operational backups.

The page uses a remotely hosted Unsplash hero photograph and Google Fonts; replace or self-host those assets if deployment requires an offline or controlled-content environment.
