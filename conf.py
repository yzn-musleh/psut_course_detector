
"""
Configuration file for PSUT Course Registration Bot

update with your credentials.
"""

# Student Portal Credentials
STUDENT_USERNAME = "YOUR PSUT PORTAL USERNAME"
STUDENT_PASSWORD = "YOUR PSUT PORTAL PASSWORD"

# Courses to Monitor
REQUIRED_COURSES = [
    {"course_no": "COURSE_ID"},
    {"course_no": "COURSE_ID"},
    {"course_no": "COURSE_ID"},
    # Add more courses as needed
]

# Bot Settings
HEADLESS_MODE = True  # Set to True to run without GUI False to debug with GUI
CHECK_INTERVAL = 1800  # Seconds between checks (for continuous monitoring mode) default 30 min

ENABLE_DESKTOP_NOTIFICATIONS = True
ENABLE_TELEGRAM_NOTIFICATIONS = True
TELEGRAM_BOT_TOKEN = "YOUR BOT TOKEN"
TELEGRAM_CHAT_ID = "YOUR CHAT ID HERE"
