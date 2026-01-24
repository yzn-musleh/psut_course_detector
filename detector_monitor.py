"""
Continuous Course Monitoring Script for PSUT

This script runs the PSUT Course Registration Bot periodically
to continuously monitor for available course seats.
"""

import time
import logging
from datetime import datetime
from plyer import notification  # pip install plyer
import requests


from models import Credentials, CourseInfo
from conf import (
    STUDENT_USERNAME, STUDENT_PASSWORD, REQUIRED_COURSES,
    HEADLESS_MODE, CHECK_INTERVAL, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ENABLE_TELEGRAM_NOTIFICATIONS,
    ENABLE_DESKTOP_NOTIFICATIONS
)

from psut_course_detector_bot import PSUTPortalBot

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('continuous_monitoring.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def send_desktop_notification(title, message: str):
    if( not ENABLE_DESKTOP_NOTIFICATIONS):
        return
    notification.notify(
        title=title,
        message=message,
        app_name="PSUT Course Bot",
        timeout=10
    )

def send_telegram_message(text):
    if( not ENABLE_TELEGRAM_NOTIFICATIONS or TELEGRAM_CHAT_ID == None or TELEGRAM_BOT_TOKEN == None):return;

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text}
    r = requests.post(url, json=payload, timeout=10)
    r.raise_for_status()
    return r.json()

def run_monitoring_cycle(credentials: Credentials, required_courses: list) -> int:
    """
    Run a single monitoring cycle.

    Args:
        credentials: Student credentials
        required_courses: List of courses to monitor

    Returns:
        int: Number of available courses found
    """
    try:
        logger.info("Starting new monitoring cycle")

        # Create new bot instance for each cycle
        bot = PSUTPortalBot(credentials, headless=HEADLESS_MODE)
        available_courses = bot.run(required_courses)

        if available_courses:
            logger.info(f"Found {len(available_courses)} available courses:")
            for course in available_courses:
                logger.info(f"  - {course}")
            send_desktop_notification("course(s) available", available_courses.__str__())
            try:
                    # Multiple courses - summary
                    message = f"**Found {len(available_courses)} Available Course(s)**\n\n"
                    for course in available_courses:
                        message += f"**{course.course_no}** - {course.course_name}\n"
                        message += f"   Section {course.section_no}: "
                        message += f"{course.max_students - course.registered_students} seats\n\n"
                    logger.info(f"Notification sent for {len(available_courses)} courses")
                    send_telegram_message(message)
            except Exception as e:
                logger.error(f"Failed to send notification: {e}")


        else:
            logger.info("No available courses found in this cycle")

        return len(available_courses)

    except Exception as e:
        logger.error(f"Error during monitoring cycle: {e}")
        return 0


def main():
    """Main continuous monitoring loop."""

    logger.info("=" * 60)
    logger.info("PSUT Course Registration Continuous Monitor")
    logger.info("=" * 60)
    logger.info(f"Monitoring {len(REQUIRED_COURSES)} courses")
    logger.info(f"Check interval: {CHECK_INTERVAL} seconds")
    logger.info(f"Headless mode: {HEADLESS_MODE}")
    logger.info("=" * 60)

    # Setup credentials
    credentials = Credentials(
        username=STUDENT_USERNAME,
        password=STUDENT_PASSWORD
    )

    cycle_count = 0
    total_found = 0

    try:
        while True:
            cycle_count += 1
            logger.info(f"\n{'=' * 60}")
            logger.info(f"Cycle #{cycle_count} - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            logger.info(f"{'=' * 60}")

            # Run monitoring cycle
            found = run_monitoring_cycle(credentials, REQUIRED_COURSES)
            total_found += found

            # Log statistics
            logger.info(f"Cycle complete. Total courses found across all cycles: {total_found}")
            logger.info(f"Next check in {CHECK_INTERVAL} seconds...")

            # Wait before next cycle
            time.sleep(CHECK_INTERVAL)

    except KeyboardInterrupt:
        logger.info("\n" + "=" * 60)
        logger.info("Monitoring stopped by user")
        logger.info(f"Total cycles completed: {cycle_count}")
        logger.info(f"Total courses found: {total_found}")
        logger.info("=" * 60)
    except Exception as e:
        logger.critical(f"Fatal error in monitoring loop: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    main()