# 🎓 PSUT Course Detector

A Python bot that monitors course availability on the PSUT student portal and notifies you instantly when seats become available. Built to reduce manual refreshing and help students register for courses on time.

---

## ✨ Features

- 🔐 Logs into the PSUT student portal automatically
- 🔍 Monitors selected courses across multiple pages
- ⏱️ Runs continuously (default: every 30 minutes)
- 🔔 Instant notifications via:
  - Telegram (private bot)
  - Desktop notifications
- ⚙️ Fully configurable (courses, interval, notifications)
- 🧑‍💻 Runs locally on Windows, macOS, and Linux

---

## ⚠️ Disclaimer

This project is intended for **personal and educational use only**.

- No security bypassing
- No aggressive scraping
- Low-frequency checks (configurable)

Use responsibly and at your own discretion.

---

## 🛠️ Tech Stack

- Python 3.x
- Selenium WebDriver
- Telegram Bot API
- plyer (desktop notifications)

---

## 📂 Project Structure
```text
psut-course-detector/
├── psut_course_detector_bot.py   # Core detection logic
├── detector_monitor.py            # Continuous monitoring loop
├── models.py                      # Data models
├── conf.py                        # User configuration
├── requirements.txt               # Dependencies
└── .venv/                         # Virtual environment
```

---

## 🚀 Quick Start

### 1️⃣ Install Python

Make sure **Python 3.X+** is installed:
```bash
python --version
```

### 2️⃣ Clone the Repository
```bash
git clone https://github.com/YOUR_USERNAME/psut-course-detector.git
cd psut-course-detector
```

### 3️⃣ Create & Activate Virtual Environment

Create the virtual environment:
```bash
python -m venv .venv
```

Activate it:

**Windows:**
```bash
.venv\Scripts\activate
```

**macOS / Linux:**
```bash
source .venv/bin/activate
```

### 4️⃣ Install Dependencies
```bash
pip install -r requirements.txt
```

### 5️⃣ Configure the Bot

Edit `conf.py`:
```python
STUDENT_USERNAME = "your_psut_username"
STUDENT_PASSWORD = "your_psut_password"

REQUIRED_COURSES = [
    {"course_no": "123456"},
    {"course_no": "654321"}
]

CHECK_INTERVAL = 1800  # 30 minutes in seconds
```

You can also enable or disable:
- Telegram notifications
- Desktop notifications
- Headless browser mode

### 6️⃣ (Optional) Telegram Notifications

1. Create a bot via [@BotFather](https://t.me/BotFather)
2. Get:
   - Bot Token
   - Chat ID
3. Add them to `conf.py`:
```python
ENABLE_TELEGRAM_NOTIFICATIONS = True
TELEGRAM_BOT_TOKEN = "your_bot_token"
TELEGRAM_CHAT_ID = "your_chat_id"
```

### 7️⃣ Run the Bot
```bash
python detector_monitor.py
```

The bot will start monitoring and notify you when a seat becomes available.

---

## 🔓 License

This project is licensed under the MIT License.  
You are free to use, modify, and distribute it.

---

## 🤝 Contributions

Issues, improvements, and suggestions are welcome.  
If this project helped you, consider giving it a ⭐ on GitHub.

---

## ⚡ Auto-register (register.py)

Signs you up for your chosen sections the moment add/drop opens, so you don't need to be at the portal.

1. `pip install -r requirements.txt` (needs Google Chrome installed)
2. `cp courses.example.json courses.json` and list your courses **in priority order**, each with its sections in priority order (backups after the first). An empty `sections` list means any section. `"any_section_fallback": true` tries any other open section after your listed ones.
3. `cp .env.example .env` and add your username (and password, or leave it empty to be asked at start).
4. Test tonight: `python register.py --dry-run --now` logs in, lists your sections with seats, and never clicks add.
5. Start it before you leave: `python register.py` (waits until `start_at` Amman time, logs in ~2.5 min early, presses search every 3 s until the add links appear, then registers).

Useful flags: `--start 10:00`, `--headless`, `--poll 3`, `--give-up 30` (minutes after opening), `--login-early 150` (seconds).

Results print at the end, go to `register.log`, and to Telegram if configured. A copy of the page is saved in `debug/` when something goes wrong.
