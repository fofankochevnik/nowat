import requests
import json
import base64
import os
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from flask import Flask, jsonify

app = Flask(__name__)

DEVKEY = os.environ.get("DEVKEY")
AUTH_TOKEN = os.environ.get("AUTH_TOKEN")
VENDOR = os.environ.get("VENDOR")
STUDENT_ID = os.environ.get("STUDENT_ID")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
GITHUB_REPO = "fofankochevnik/fofankochevnik.github.io"
GITHUB_BRANCH = "main"

BASE_URL = "https://edu.schools48.ru/apiv3"

SUBJECT_MAP = {
    "Математика": "math",
    "Русский язык": "rus",
    "Литературное чтение": "lit",
    "Английский язык": "eng",
    "Окружающий мир": "okr",
}

def fetch_homework():
    tomorrow = datetime.now() + timedelta(days=1)
    week_later = datetime.now() + timedelta(days=7)
    startdate = tomorrow.strftime("%Y%m%d")
    enddate = week_later.strftime("%Y%m%d")

    url = (
        f"{BASE_URL}/gethomework"
        f"?devkey={DEVKEY}"
        f"&out_format=json"
        f"&auth_token={AUTH_TOKEN}"
        f"&vendor={VENDOR}"
        f"&student={STUDENT_ID}"
        f"&startdate={startdate}"
        f"&enddate={enddate}"
    )

    resp = requests.get(url, timeout=15)
    data = resp.json()

    if data["response"]["state"] != 200:
        raise Exception(f"API error: {data['response']['error']}")

    days = data["response"]["result"]["students"][STUDENT_ID]["days"]

    # Берём ближайший день с домашкой
    hw_data = {}
    chosen_date = None

    for date_str in sorted(days.keys()):
        day = days[date_str]
        items = day.get("items", {})
        if not items:
            continue
        chosen_date = date_str
        for subject_name, subject_data in items.items():
            subject_id = SUBJECT_MAP.get(subject_name)
            if not subject_id:
                continue
            hw_entries = subject_data.get("homework", {})
            hw_text = " ".join(v["value"] for v in hw_entries.values() if v.get("value"))
            if hw_text:
                hw_data[subject_id] = hw_text
        break  # берём только первый день с домашкой

    return hw_data, chosen_date

def save_to_github(hw_data, date_str):
    content = json.dumps({
        "date": date_str,
        "subjects": [{"id": k, "hw": v} for k, v in hw_data.items()]
    }, ensure_ascii=False, indent=2)

    encoded = base64.b64encode(content.encode("utf-8")).decode("utf-8")
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Content-Type": "application/json",
    }

    sha = ""
    r = requests.get(
        f"https://api.github.com/repos/{GITHUB_REPO}/contents/homework.json",
        headers=headers
    )
    if r.ok:
        sha = r.json().get("sha", "")

    body = {
        "message": f"update homework {date_str}",
        "content": encoded,
        "branch": GITHUB_BRANCH,
    }
    if sha:
        body["sha"] = sha

    resp = requests.put(
        f"https://api.github.com/repos/{GITHUB_REPO}/contents/homework.json",
        headers=headers,
        json=body,
        timeout=15
    )
    return resp.ok

def job():
    print(f"[{datetime.now()}] запускаю получение домашки...")
    try:
        hw_data, date_str = fetch_homework()
        if not hw_data:
            print("домашки нет")
            return
        ok = save_to_github(hw_data, date_str)
        print(f"сохранено: {ok}, дата: {date_str}, предметов: {len(hw_data)}")
    except Exception as e:
        print(f"ошибка: {e}")

# Запуск планировщика
scheduler = BackgroundScheduler(timezone="Europe/Moscow")
scheduler.add_job(job, "cron", hour=13, minute=0)
scheduler.start()

@app.route("/")
def index():
    return jsonify({"status": "ok"})

@app.route("/run")
def run_now():
    try:
        hw_data, date_str = fetch_homework()
        ok = save_to_github(hw_data, date_str)
        return jsonify({"ok": ok, "date": date_str, "subjects": hw_data})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)