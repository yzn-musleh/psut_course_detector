import sys
import time
import logging
from typing import List, Dict, Optional

from models import *
from conf import (REQUIRED_COURSES, STUDENT_PASSWORD, STUDENT_USERNAME, HEADLESS_MODE, CHECK_INTERVAL)
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('course_registration.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class PSUTPortalBot:
    """Automates interaction with PSUT student portal for course registration."""

    BASE_URL = "https://portal.psut.edu.jo:5050/StudentServices/StudentRegistration.aspx"
    DEFAULT_TIMEOUT = 15

    def __init__(self, credentials: Credentials, headless: bool = False):
        self.credentials = credentials
        self.headless = headless
        self.driver: Optional[webdriver.Chrome] = None
        self.wait: Optional[WebDriverWait] = None



    def setup_driver(self) -> None:
        """Initialize Chrome WebDriver with appropriate options."""
        chrome_options = Options()

        if self.headless:
            chrome_options.add_argument("--headless=new")

        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")

        self.driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=chrome_options
        )
        self.wait = WebDriverWait(self.driver, self.DEFAULT_TIMEOUT)

    logger.info("WebDriver initialized successfully")

    def login(self) -> bool:
        """
        Authenticate with the student portal.

        Returns:
            bool: True if login successful, False otherwise
        """
        try:
            logger.info("Navigating to login page")
            self.driver.get(self.BASE_URL)

            # Enter credentials
            username_field = self.wait.until(
                EC.presence_of_element_located((By.ID, "UserID"))
            )
            username_field.send_keys(self.credentials.username)

            password_field = self.driver.find_element(By.ID, "loginPass")
            password_field.send_keys(self.credentials.password)

            # Submit login
            login_button = self.driver.find_element(
                By.CSS_SELECTOR, "button.btn.btn-outline-info"
            )
            login_button.click()

            logger.info("Login credentials submitted")
            return True

        except Exception as e:
            logger.error(f"Login failed: {e}")
            return False

    def close_modal_if_present(self) -> None:
        """Close any popup modals that may appear."""
        try:
            self.driver.refresh()
            close_button = self.wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "button.close"))
            )
            close_button.click()
            logger.info("Modal closed")
        except TimeoutException:
            logger.debug("No modal found")

    def navigate_to_academic_system(self) -> None:
        """Navigate to النظام الاكاديمي and switch to new tab."""
        try:
            link = self.wait.until(EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "a[href='/Home/RegWebStudent?target=_blank']")
            ))
            link.click()

            # Switch to new tab
            self.driver.switch_to.window(self.driver.window_handles[-1])
            logger.info("Navigated to النظام الاكاديمي")

        except Exception as e:
            logger.error(f"Failed to navigate to النظام الاكاديمي: {e}")
            raise

    def navigate_to_add_drop(self) -> None:
        """Navigate to the course add/drop section."""
        try:
            # Click registration menu header
            registration_header = self.wait.until(EC.element_to_be_clickable(
                (By.XPATH, "//td[@id='sideMenuDisk']//h3[contains(text(),'التسجيل')]")
            ))
            registration_header.click()
            logger.info("Clicked registration menu")

            # Wait for submenu to be visible
            self.wait.until(EC.visibility_of_element_located((
                By.XPATH,
                "//td[@id='sideMenuDisk']//h3[contains(text(),'التسجيل')]/"
                "following-sibling::ul[not(contains(@style,'display:none'))]"
            )))

            # Click add/drop link
            add_drop_link = self.wait.until(EC.element_to_be_clickable((
                By.XPATH,
                "//td[@id='sideMenuDisk']//h3[contains(text(),'التسجيل')]/"
                "following-sibling::ul//a[contains(normalize-space(text()), 'السحب والإضافة')]"
            )))
            add_drop_link.click()
            logger.info("Navigated to add/drop section")

        except Exception as e:
            logger.error(f"Failed to navigate to add/drop: {e}")
            raise

    def click_confirm_button(self) -> None:
        """Click the confirmation (موافق) button."""
        try:
            confirm_button = self.wait.until(
                EC.element_to_be_clickable((By.ID, "ContentPlaceHolder1_btnGoToReg"))
            )
            confirm_button.click()
            logger.info("Clicked confirmation button")
        except Exception as e:
            logger.error(f"Failed to click confirmation button: {e}")
            raise

    def click_search_button(self) -> None:
        """Click the search (بحث) button."""
        try:
            search_button = self.wait.until(
                EC.element_to_be_clickable((By.ID, "ContentPlaceHolder1_btnSearch"))
            )
            search_button.click()
            logger.info("Clicked search button")
            time.sleep(2)  # Wait for results to load
        except Exception as e:
            logger.error(f"Failed to click search button: {e}")
            raise

    def extract_course_from_row(self, row) -> Optional[CourseInfo]:
        """
        Extract course information from a table row.

        Args:
            row: get course data in a row

        Returns:
            CourseInfo object if valid, None otherwise
        """
        try:
            cells = row.find_elements(By.TAG_NAME, "td")
            if not cells or len(cells) < 10:
                return None

            course_no = cells[0].text.strip()
            course_name = cells[1].text.strip()
            section_no = cells[3].text.strip()
            max_students = int(cells[8].text.strip() or "0")
            registered_students = int(cells[9].text.strip() or "0")

            return CourseInfo(
                course_no=course_no,
                course_name=course_name,
                section_no=section_no,
                max_students=max_students,
                registered_students=registered_students
            )

        except (ValueError, IndexError) as e:
            logger.warning(f"Failed to parse course row: {e}")
            return None

    def get_courses_from_current_page(
            self,
            required_course_numbers: set
    ) -> List[CourseInfo]:
        """
        Extract available courses from the current page.

        Args:
            required_course_numbers: Set of course numbers to filter

        Returns:
            List of available CourseInfo objects
        """
        available_courses = []

        try:
            self.wait.until(EC.presence_of_element_located(
                (By.ID, "ContentPlaceHolder1_gvRegistrationCoursesSchedule")
            ))

            rows = self.driver.find_elements(
                By.CSS_SELECTOR,
                "#ContentPlaceHolder1_gvRegistrationCoursesSchedule tr"
            )[1:]

            for row in rows:
                course = self.extract_course_from_row(row)

                if course and course.is_available and course.course_no in required_course_numbers:
                    available_courses.append(course)
                    logger.info(f"[AVAILABLE] {course}")

        except Exception as e:
            logger.error(f"Error extracting courses from page: {e}")

        return available_courses

    def navigate_to_next_page(self) -> bool:
        """
        Navigate to the next pagination page.

        Returns:
            bool: True if next page exists and was navigated to, False otherwise
        """
        try:
            # Get current page number
            current_page_elem = self.driver.find_element(
                By.CSS_SELECTOR, "tr.paging td table tbody tr td span"
            )
            current_page = int(current_page_elem.text.strip())

            # Find pagination cells
            pagination_cells = self.driver.find_elements(
                By.CSS_SELECTOR, "tr.paging td table tbody tr td"
            )

            # Look for next page link
            for cell in pagination_cells:
                links = cell.find_elements(By.TAG_NAME, "a")
                if links:
                    page_text = links[0].text.strip()
                    if page_text.isdigit() and int(page_text) > current_page:
                        # Found next page
                        old_table = self.driver.find_element(
                            By.ID, "ContentPlaceHolder1_gvRegistrationCoursesSchedule"
                        )
                        links[0].click()

                        # Wait for page to reload
                        self.wait.until(EC.staleness_of(old_table))
                        self.wait.until(EC.presence_of_element_located(
                            (By.ID, "ContentPlaceHolder1_gvRegistrationCoursesSchedule")
                        ))
                        logger.info(f"Navigated to page {page_text}")
                        return True

            return False

        except Exception as e:
            logger.debug(f"No more pages or error in pagination: {e}")
            return False

    def get_all_available_courses(
            self,
            required_course_numbers: set
    ) -> List[CourseInfo]:
        """
        Get all available courses across all pagination pages.

        Args:
            required_course_numbers: Set of course numbers to filter

        Returns:
            List of all available CourseInfo objects
        """
        all_courses = []
        page_count = 0

        while True:
            page_count += 1
            logger.info(f"Processing page {page_count}")

            courses = self.get_courses_from_current_page(required_course_numbers)
            all_courses.extend(courses)

            if not self.navigate_to_next_page():
                break

        logger.info(f"Found {len(all_courses)} available courses across {page_count} pages")
        return all_courses


    def run(
            self,
            required_courses: List[Dict[str, str]]
    ) -> List[CourseInfo]:
        """
        Main execution flow for the bot.

        Args:
            required_courses: List of dicts with 'course_no' keys

        Returns:
            List of available CourseInfo objects
        """
        try:
            self.setup_driver()

            if not self.login():
                raise Exception("Login failed")

            self.close_modal_if_present()
            self.navigate_to_academic_system()

            time.sleep(5)  # Allow page to stabilize

            self.navigate_to_add_drop()
            self.click_confirm_button()
            self.click_search_button()

            required_course_numbers = {course["course_no"] for course in required_courses}
            available_courses = self.get_all_available_courses(
                required_course_numbers
            )

            return available_courses

        except Exception as e:
            logger.error(f"Bot execution failed: {e}")
            raise
        finally:
            self.cleanup()

    def cleanup(self) -> None:
        """Clean up resources and close the browser."""
        if self.driver:
            self.driver.quit()
            logger.info("Browser closed")


def main():
    """Main entry point for the application."""

    # Configuration
    credentials = Credentials(
        username=STUDENT_USERNAME,
        password=STUDENT_PASSWORD
    )

    # Initialize bot
    bot = PSUTPortalBot(credentials, headless=HEADLESS_MODE)


    # Run the bot
    try:
        available_courses = bot.run(REQUIRED_COURSES)

        print("\n" + "=" * 50)
        print("AVAILABLE COURSES SUMMARY")
        print("=" * 50)
        for course in available_courses:
            print(course)
        print("=" * 50)

    except KeyboardInterrupt:
        logger.info("Program interrupted by user")
    except Exception as e:
        logger.error(f"Program failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

