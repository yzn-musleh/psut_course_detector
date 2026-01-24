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
