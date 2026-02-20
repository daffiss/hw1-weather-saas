import datetime as dt
import json

import requests
from flask import Flask, jsonify, request

API_TOKEN = ""
RSA_KEY = ""
LLM_API_KEY = ""

app = Flask(__name__)


class InvalidUsage(Exception):
    status_code = 400

    def __init__(self, message, status_code=None, payload=None):
        Exception.__init__(self)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        self.payload = payload

    def to_dict(self):
        rv = dict(self.payload or ())
        rv["message"] = self.message
        return rv


def get_weather(location: str, date: str):
    if not RSA_KEY:
        raise InvalidUsage("weather API key is not set (RSA_KEY)", status_code=500)

    base_url = "https://weather.visualcrossing.com/VisualCrossingWebServices/rest/services/timeline"
    url = f"{base_url}/{location}/{date}"

    params = {
        "key": RSA_KEY,
        "unitGroup": "metric",
        "include": "days",
        "contentType": "json",
    }

    response = requests.get(url, params=params)

    if response.status_code != requests.codes.ok:
        raise InvalidUsage(response.text, status_code=response.status_code)

    data = json.loads(response.text)

    try:
        day = data["days"][0]
    except (KeyError, IndexError, TypeError):
        raise InvalidUsage("unexpected weather API response format", status_code=500)

    weather = {
        "temp_c": day.get("temp"),
        "wind_kph": day.get("windspeed"),
        "pressure_mb": day.get("pressure"),
        "humidity": day.get("humidity"),
        "description": day.get("description")
    }
    return weather


def get_ai_recommendation(weather_data: dict) -> str:
    if not LLM_API_KEY:
        return "LLM API key is not set"

    prompt = (
        f"The temperature outside is {weather_data.get('temp_c')}°C, "
        f"wind speed is {weather_data.get('wind_kph')} kph, "
        f"conditions: {weather_data.get('description')}. "
        "Give a very short advice (1 sentence) on what to wear and whether an umbrella is needed today."
    )

    url = "https://openrouter.ai/api/v1/chat/completions"

    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/daria-vereitinova/kma-weather",
        "X-Title": "KMA Weather SaaS HW"
    }

    payload = {
        "model": "arcee-ai/trinity-large-preview:free",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 60
    }

    try:
        response = requests.post(url, headers=headers, json=payload)

        if response.status_code != requests.codes.ok:
            return f"Error {response.status_code}: {response.text}"

        data = response.json()
        recommendation = data["choices"][0]["message"]["content"].strip()
        return recommendation
    except Exception as e:
        return f"AI generation error: {str(e)}"


@app.errorhandler(InvalidUsage)
def handle_invalid_usage(error):
    response = jsonify(error.to_dict())
    response.status_code = error.status_code
    return response


@app.route("/")
def home_page():
    return "<p><h2>KMA HW1: Weather SaaS.</h2></p>"


@app.route("/content/api/v1/integration/generate", methods=["POST"])
def weather_endpoint():
    json_data = request.get_json()

    if json_data is None:
        raise InvalidUsage("invalid json", status_code=400)

    if json_data.get("token") is None:
        raise InvalidUsage("token is required", status_code=400)

    token = json_data.get("token")

    if token != API_TOKEN:
        raise InvalidUsage("wrong API token", status_code=403)

    requester_name = json_data.get("requester_name")
    location = json_data.get("location")
    date = json_data.get("date")

    if not requester_name:
        raise InvalidUsage("requester_name is required", status_code=400)
    if not location:
        raise InvalidUsage("location is required", status_code=400)
    if not date:
        raise InvalidUsage("date is required", status_code=400)

    weather = get_weather(location, date)
    ai_recommendation = get_ai_recommendation(weather)

    timestamp_utc = dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")

    result = {
        "requester_name": requester_name,
        "timestamp": timestamp_utc,
        "location": location,
        "date": date,
        "weather": weather,
        "ai_recommendation": ai_recommendation
    }

    return result