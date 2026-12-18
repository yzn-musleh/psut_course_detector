"""
PSUT auto-register: signs you up for your chosen sections as soon as
add/drop opens.

How it works
  1. Logs in a couple of minutes before the opening time and opens the
     add/drop page (same path as the seat checker).
  2. From the opening time it presses search every few seconds until the
     "add" links show up next to your courses.
  3. For each course, in the order you listed them, it tries your sections
     in priority order and clicks the add link on the first one with a seat.
     If the portal says no (full, clash, ...) it tries the next section.
  4. Prints (and optionally sends to Telegram) what got registered.

Run `python register.py --dry-run --now` first: it logs in, checks your
sections and saves a copy of the page, but never clicks add.

Your password never goes into this file. Put it in environment variables
or a local .env file (see .env.example), or type it when asked.
"""

import argparse
import getpass
import json
import logging
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
from selenium import webdriver
from selenium.common.exceptions import (NoAlertPresentException,
                                        TimeoutException, WebDriverException)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

HERE = Path(__file__).resolve().parent
LOGIN_URL = os.environ.get("PSUT_LOGIN_URL", "https://portal.psut.edu.jo:5050/StudentServices/StudentRegistration.aspx")
GRID_ID = "ContentPlaceHolder1_gvRegistrationCoursesSchedule"
SEARCH_BTN_ID = "ContentPlaceHolder1_btnSearch"
CONFIRM_BTN_ID = "ContentPlaceHolder1_btnGoToReg"
ADD_COLUMN = 10  # 11th column holds the "إضافة المادة" link

FAIL_WORDS = ["لم يتم", "لا يمكن", "لا يسمح", "غير مسموح", "تعارض", "مكتمل", "ممتلئ",
              "مغلق", "خطأ", "فشل", "تجاوز", "لا يوجد", "عذرا", "عذراً",
              "error", "full", "conflict", "not allowed", "failed", "closed"]
OK_WORDS = ["بنجاح", "تمت", "تم ", "تم اضافة", "تم إضافة", "success", "added"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler(HERE / "register.log", encoding="utf-8"),
              logging.StreamHandler()],
)
log = logging.getLogger("register")


# ---------------------------------------------------------------- config ---

def load_dotenv(path: Path) -> None:
    """Tiny .env reader so no extra package is needed."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def get_credentials() -> Tuple[str, str]:
    load_dotenv(HERE / ".env")
    user = os.environ.get("PSUT_USERNAME", "").strip()
    pwd = os.environ.get("PSUT_PASSWORD", "")
    if not user:
        user = input("PSUT username: ").strip()
    if not pwd:
        pwd = getpass.getpass("PSUT password (not shown): ")
    if not user or not pwd:
        sys.exit("Username and password are needed.")
    return user, pwd


@dataclass
class WantedCourse:
    course_no: str
    sections: List[str]          # priority order; empty = any section
    any_section_fallback: bool   # after the listed ones, try any other section
    name: str = ""

    def rank(self, section: str) -> Optional[int]:
        if not self.sections:
            return 0
        if section in self.sections:
            return self.sections.index(section)
        return len(self.sections) if self.any_section_fallback else None


def load_courses(path: Path) -> Tuple[List[WantedCourse], Optional[str]]:
    if not path.exists():
        sys.exit(f"{path.name} not found. Copy courses.example.json to courses.json and fill it in.")
    data = json.loads(path.read_text(encoding="utf-8"))
    courses = []
    for c in data["courses"]:
        courses.append(WantedCourse(
            course_no=str(c["course_no"]).strip(),
            sections=[str(s).strip() for s in c.get("sections", [])],
            any_section_fallback=bool(c.get("any_section_fallback", False)),
            name=c.get("name", ""),
        ))
    if not courses:
        sys.exit("courses.json has no courses.")
    return courses, data.get("start_at")


def amman_now() -> datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Asia/Amman")).replace(tzinfo=None)
    except Exception:  # no tz database (some Windows installs): use the PC clock
        return datetime.now()


def parse_start(text: str) -> datetime:
    parts = [int(p) for p in text.split(":")]
    while len(parts) < 3:
        parts.append(0)
    now = amman_now()
    start = now.replace(hour=parts[0], minute=parts[1], second=parts[2], microsecond=0)
    if start < now - timedelta(hours=1):
        start += timedelta(days=1)
    return start


def sleep_until(when: datetime, label: str) -> None:
    while True:
        left = (when - amman_now()).total_seconds()
        if left <= 0:
            return
        if left > 60:
            log.info(f"Waiting {int(left // 60)} min {int(left % 60)} s until {label} ({when:%H:%M:%S} Amman time)")
        time.sleep(min(left, 60 if left > 90 else 1))


# ----------------------------------------------------------------- portal ---

@dataclass
class Row:
    course_no: str
    name: str
    section: str
    max_students: int
    registered: int
    page: int
    index: int            # row index inside the grid on its page
    add_text: Optional[str]  # None = no add link in that row

    @property
    def seats(self) -> int:
        return self.max_students - self.registered


SCAN_JS = """
const t = document.getElementById(arguments[0]);
if (!t) return null;
const out = [];
const rows = t.querySelectorAll(':scope > tbody > tr, :scope > tr');
rows.forEach((tr, i) => {
  if (tr.classList.contains('paging')) return;
  const tds = tr.querySelectorAll(':scope > td');
  if (tds.length < 10) return;
  const a = tds.length > arguments[1] ? tds[arguments[1]].querySelector('a') : null;
  out.push({i: i, cells: Array.from(tds).map(td => (td.innerText || '').trim()),
            add: a ? ((a.innerText || a.title || 'link').trim() || 'link') : null});
});
return out;
"""

PAGER_JS = """
const t = document.getElementById(arguments[0]);
if (!t) return null;
const pager = t.querySelector('tr.paging');
if (!pager) return {current: 1, links: []};
const span = pager.querySelector('span');
const links = Array.from(pager.querySelectorAll('a')).map((a, k) => ({k: k, text: (a.innerText || '').trim()}));
return {current: span ? parseInt(span.innerText.trim()) : 1, links: links};
"""

MESSAGES_JS = """
const seen = new Set(); const out = [];
const sel = '[id*="lbl"], [id*="Lbl"], [id*="Msg"], [id*="msg"], .alert, .modal.show, .modal.in, .validation-summary-errors, .text-danger, .text-success';
document.querySelectorAll(sel).forEach(el => {
  const r = el.getBoundingClientRect();
  if (r.width === 0 && r.height === 0) return;
  const s = (el.innerText || '').trim().replace(/\\s+/g, ' ');
  if (s.length < 2 || s.length > 400 || seen.has(s)) return;
  seen.add(s); out.push(s);
});
return out;
"""


class Portal:
    def __init__(self, username: str, password: str, headless: bool):
        self.username = username
        self.password = password
        self.headless = headless
        self.driver: Optional[webdriver.Chrome] = None

    # -- browser ------------------------------------------------------------
    def start(self) -> None:
        opts = Options()
        if self.headless:
            opts.add_argument("--headless=new")
        opts.add_argument("--window-size=1600,1000")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--no-sandbox")
        if os.environ.get("CHROME_BINARY"):
            opts.binary_location = os.environ["CHROME_BINARY"]
        # Selenium 4.10+ finds/downloads the right chromedriver by itself.
        service = None
        if os.environ.get("CHROMEDRIVER_PATH"):
            from selenium.webdriver.chrome.service import Service
            service = Service(os.environ["CHROMEDRIVER_PATH"])
        self.driver = webdriver.Chrome(options=opts, service=service)
        self.driver.set_page_load_timeout(40)

    def quit(self) -> None:
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None

    def wait(self, seconds: float = 15) -> WebDriverWait:
        return WebDriverWait(self.driver, seconds)

    def click(self, el) -> None:
        try:
            self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
            el.click()
        except WebDriverException:
            self.driver.execute_script("arguments[0].click();", el)

    def grid_present(self) -> bool:
        return bool(self.driver.find_elements(By.ID, GRID_ID))

    # -- login and navigation -------------------------------------------------
    def login(self) -> None:
        d = self.driver
        log.info("Opening the portal login page")
        d.get(LOGIN_URL)
        self.wait().until(EC.presence_of_element_located((By.ID, "UserID"))).send_keys(self.username)
        d.find_element(By.ID, "loginPass").send_keys(self.password)
        self.click(d.find_element(By.CSS_SELECTOR, "button.btn.btn-outline-info"))
        # Logged in once the academic-system link (or the notice popup) shows.
        try:
            self.wait(20).until(lambda drv: drv.find_elements(
                By.CSS_SELECTOR, "a[href='/Home/RegWebStudent?target=_blank'], button.close"))
        except TimeoutException:
            raise RuntimeError("Login did not go through. Check the username and password.")
        log.info("Logged in")
        for btn in d.find_elements(By.CSS_SELECTOR, "button.close"):
            if btn.is_displayed():
                self.click(btn)
                log.info("Closed the notice popup")
                break

    def open_academic_system(self) -> None:
        d = self.driver
        link = self.wait().until(EC.presence_of_element_located(
            (By.CSS_SELECTOR, "a[href='/Home/RegWebStudent?target=_blank']")))
        before = len(d.window_handles)
        for attempt in range(3):
            try:
                self.click(link)
                break
            except WebDriverException:
                time.sleep(1)
        self.wait().until(lambda drv: len(drv.window_handles) > before or "RegWeb" in drv.current_url)
        d.switch_to.window(d.window_handles[-1])
        self.wait(20).until(EC.presence_of_element_located((By.ID, "sideMenuDisk")))
        log.info("Opened the academic system")

    def open_add_drop(self) -> None:
        """From the academic system page to the add/drop course list."""
        d = self.driver
        link_xpath = ("//td[@id='sideMenuDisk']//h3[contains(text(),'التسجيل')]/following-sibling::ul"
                      "//a[contains(normalize-space(text()), 'السحب والإضافة')]")
        links = [a for a in d.find_elements(By.XPATH, link_xpath) if a.is_displayed()]
        if not links:
            header = self.wait().until(EC.presence_of_element_located(
                (By.XPATH, "//td[@id='sideMenuDisk']//h3[contains(text(),'التسجيل')]")))
            self.click(header)
            self.wait().until(EC.visibility_of_element_located((By.XPATH, link_xpath)))
            links = [a for a in d.find_elements(By.XPATH, link_xpath) if a.is_displayed()]
        self.click(links[0])
        self.click(self.wait().until(EC.presence_of_element_located((By.ID, CONFIRM_BTN_ID))))
        self.wait().until(EC.presence_of_element_located((By.ID, SEARCH_BTN_ID)))
        log.info("Opened add/drop")

    def full_login(self) -> None:
        self.quit()
        self.start()
        self.login()
        self.open_academic_system()
        self.open_add_drop()

    def search(self) -> None:
        """Press search and wait for the course table to come back."""
        d = self.driver
        if not d.find_elements(By.ID, SEARCH_BTN_ID):
            self.open_add_drop()
        old = d.find_elements(By.ID, GRID_ID)
        self.click(d.find_element(By.ID, SEARCH_BTN_ID))
        if old:
            try:
                self.wait(20).until(EC.staleness_of(old[0]))
            except TimeoutException:
                pass
        self.wait(20).until(EC.presence_of_element_located((By.ID, GRID_ID)))

    # -- reading the table ------------------------------------------------------
    def pager(self) -> Dict:
        return self.driver.execute_script(PAGER_JS, GRID_ID) or {"current": 1, "links": []}

    def scan_page(self, page: int, wanted: set) -> List[Row]:
        raw = self.driver.execute_script(SCAN_JS, GRID_ID, ADD_COLUMN) or []
        rows = []
        for r in raw:
            c = r["cells"]
            if c[0] not in wanted:
                continue
            try:
                rows.append(Row(course_no=c[0], name=c[1], section=c[3],
                                max_students=int(c[8] or 0), registered=int(c[9] or 0),
                                page=page, index=r["i"], add_text=r["add"]))
            except (ValueError, IndexError):
                continue
        return rows

    def go_to_page(self, target: int) -> bool:
        for _ in range(25):
            info = self.pager()
            cur = info["current"]
            if cur == target:
                return True
            numbered = [(int(l["text"]), l["k"]) for l in info["links"] if l["text"].isdigit()]
            exact = [k for n, k in numbered if n == target]
            if exact:
                k = exact[0]
            else:  # target not shown: jump via "..." in the right direction
                dots = [l["k"] for l in info["links"] if not l["text"].isdigit()]
                if not dots:
                    return False
                k = dots[-1] if target > cur else dots[0]
            old = self.driver.find_element(By.ID, GRID_ID)
            link = self.driver.find_elements(By.CSS_SELECTOR, f"#{GRID_ID} tr.paging a")[k]
            self.click(link)
            self.wait(20).until(EC.staleness_of(old))
            self.wait(20).until(EC.presence_of_element_located((By.ID, GRID_ID)))
        return False

    def scan_all(self, wanted: set) -> List[Row]:
        """Read every page of the table, keeping only your courses."""
        if not self.grid_present():
            self.search()
        self.go_to_page(1)
        rows, page, seen_pages = [], 1, set()
        while page not in seen_pages:
            seen_pages.add(page)
            rows.extend(self.scan_page(page, wanted))
            if not self.go_to_page(page + 1):
                break
            page = self.pager()["current"]
        return rows

    # -- adding -------------------------------------------------------------------
    def add(self, row: Row) -> Tuple[str, str]:
        """Click add on one row. Returns (result, what the portal said)."""
        d = self.driver
        if not self.grid_present():
            self.search()
        if not self.go_to_page(row.page):
            return "fail", "could not reach its page in the table"
        fresh = [r for r in self.scan_page(row.page, {row.course_no}) if r.section == row.section]
        if not fresh:
            return "fail", "section not found on its page any more"
        fresh = fresh[0]
        if fresh.add_text is None:
            return "fail", "no add link in that row"
        if fresh.seats <= 0:
            return "fail", f"full ({fresh.registered}/{fresh.max_students})"
        tr = d.find_element(By.ID, GRID_ID).find_elements(By.XPATH, "./tbody/tr | ./tr")[fresh.index]
        link = tr.find_elements(By.XPATH, "./td")[ADD_COLUMN].find_element(By.TAG_NAME, "a")
        log.info(f"Clicking add: {row.course_no} section {row.section} ({fresh.seats} seats left)")
        self.click(link)

        said = []
        # Confirm box ("are you sure?") and/or a result box.
        for timeout in (4, 2, 1):
            try:
                WebDriverWait(d, timeout).until(EC.alert_is_present())
                alert = d.switch_to.alert
                said.append(alert.text.strip())
                alert.accept()
            except (TimeoutException, NoAlertPresentException):
                break
        try:
            self.wait(20).until(lambda drv: drv.execute_script("return document.readyState") == "complete")
        except TimeoutException:
            pass
        time.sleep(0.8)
        try:
            said.extend(d.execute_script(MESSAGES_JS) or [])
        except WebDriverException:
            pass
        for btn in d.find_elements(By.CSS_SELECTOR, ".modal.show button.close, .modal.in button.close"):
            if btn.is_displayed():
                self.click(btn)

        # Look at the same row again: a registered section usually loses its add link.
        changed = None
        try:
            if not self.grid_present():
                self.search()
            if self.go_to_page(row.page):
                again = [r for r in self.scan_page(row.page, {row.course_no}) if r.section == row.section]
                if again:
                    changed = again[0].add_text != fresh.add_text or again[0].registered > fresh.registered
        except WebDriverException:
            pass

        checked = [s for s in said if s and "هل" not in s and "?" not in s and "؟" not in s]
        text = " | ".join(checked)
        low = " ".join(checked).lower()
        if any(w in low for w in FAIL_WORDS):
            return "fail", text
        if any(w in low for w in OK_WORDS) or changed:
            return "ok", text
        return "unsure", text


# ------------------------------------------------------------------- flow ---

def pick_candidates(course: WantedCourse, rows: List[Row]) -> List[Row]:
    mine = [r for r in rows if r.course_no == course.course_no and course.rank(r.section) is not None]
    mine.sort(key=lambda r: (course.rank(r.section), -r.seats))
    return mine


def describe(course: WantedCourse, rows: List[Row]) -> str:
    mine = [r for r in rows if r.course_no == course.course_no]
    if not mine:
        return f"{course.course_no}: not found in the add/drop list"
    name = mine[0].name
    parts = []
    for r in sorted(mine, key=lambda r: (course.rank(r.section) is None, course.rank(r.section) or 0)):
        tag = "" if course.rank(r.section) is not None else " (not in your list)"
        link = "add link" if r.add_text else "no add link yet"
        parts.append(f"   section {r.section}: {r.registered}/{r.max_students}, {link}{tag}")
    return f"{course.course_no} {name}\n" + "\n".join(parts)


def notify(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      json={"chat_id": chat, "text": text}, timeout=10)
    except Exception as e:
        log.warning(f"Telegram message failed: {e}")


def save_debug(portal: Portal, tag: str) -> None:
    folder = HERE / "debug"
    folder.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%H%M%S")
    try:
        (folder / f"{tag}-{stamp}.html").write_text(portal.driver.page_source, encoding="utf-8")
        portal.driver.save_screenshot(str(folder / f"{tag}-{stamp}.png"))
        log.info(f"Saved a copy of the page in debug/{tag}-{stamp}.html")
    except Exception as e:
        log.warning(f"Could not save page copy: {e}")


def wait_for_opening(portal: Portal, wanted: set, poll: float, give_up: datetime) -> List[Row]:
    """Search every few seconds until add links show up for your courses."""
    failures = 0
    while amman_now() < give_up:
        try:
            portal.search()
            rows = portal.scan_all(wanted)
            if any(r.add_text for r in rows):
                log.info("Add links are showing. Registering now.")
                return rows
            log.info(f"Not open yet ({len(rows)} of your sections listed, no add links). Trying again in {poll:g} s")
            failures = 0
        except Exception as e:
            failures += 1
            log.warning(f"Check failed ({failures}): {str(e).splitlines()[0][:200]}")
            if failures >= 3:
                log.info("Logging in again")
                try:
                    portal.full_login()
                    failures = 0
                except Exception as e2:
                    log.warning(f"Login again failed: {str(e2).splitlines()[0][:200]}")
        time.sleep(poll)
    return []


def register_all(portal: Portal, courses: List[WantedCourse], rows: List[Row],
                 give_up: datetime, poll: float) -> Dict[str, Tuple[str, str]]:
    results: Dict[str, Tuple[str, str]] = {}
    wanted = {c.course_no for c in courses}
    for round_no in range(1, 4):
        pending = [c for c in courses if c.course_no not in results or results[c.course_no][0] == "fail"]
        if not pending or amman_now() >= give_up:
            break
        if round_no > 1:
            log.info(f"Round {round_no}: trying again for {len(pending)} course(s)")
            time.sleep(poll)
            try:
                portal.search()
                rows = portal.scan_all(wanted)
            except Exception as e:
                log.warning(f"Rescan failed: {e}")
                try:
                    portal.full_login()
                    rows = portal.scan_all(wanted)
                except Exception as e2:
                    log.error(f"Could not get back in: {e2}")
                    break
        for course in pending:
            candidates = pick_candidates(course, rows)
            if not candidates:
                results[course.course_no] = ("fail", "none of your sections are in the list")
                continue
            last = ("fail", "every listed section was full or had no add link")
            for cand in candidates:
                if cand.seats <= 0:
                    last = ("fail", f"section {cand.section} full ({cand.registered}/{cand.max_students})")
                    continue
                try:
                    result, said = portal.add(cand)
                except Exception as e:
                    result, said = "fail", f"error: {str(e).splitlines()[0][:200]}"
                    try:
                        portal.search()
                    except Exception:
                        try:
                            portal.full_login()
                        except Exception:
                            pass
                log.info(f"  -> {course.course_no} section {cand.section}: {result.upper()} {said}")
                last = (result, f"section {cand.section}: {said}" if said else f"section {cand.section}")
                if result in ("ok", "unsure"):
                    break  # don't add a second section of the same course
            results[course.course_no] = last
    return results


def main() -> None:
    ap = argparse.ArgumentParser(description="Register PSUT sections the moment add/drop opens.")
    ap.add_argument("--dry-run", action="store_true", help="log in and check sections, never click add")
    ap.add_argument("--now", action="store_true", help="don't wait for the opening time")
    ap.add_argument("--start", help="opening time, Amman time, e.g. 10:00 (default: start_at in courses.json)")
    ap.add_argument("--login-early", type=int, default=150, help="seconds before opening to log in (default 150)")
    ap.add_argument("--poll", type=float, default=3, help="seconds between checks while waiting (default 3)")
    ap.add_argument("--give-up", type=int, default=30, help="minutes after opening to stop trying (default 30)")
    ap.add_argument("--headless", action="store_true", help="run Chrome without a window")
    ap.add_argument("--courses", default=str(HERE / "courses.json"))
    args = ap.parse_args()

    courses, start_at = load_courses(Path(args.courses))
    wanted = {c.course_no for c in courses}
    username, password = get_credentials()

    opening = amman_now() if args.now else parse_start(args.start or start_at or "10:00")
    give_up = opening + timedelta(minutes=args.give_up)
    log.info("Courses in priority order: " + ", ".join(
        f"{c.course_no}[{','.join(c.sections) or 'any'}]" for c in courses))
    if not args.now:
        log.info(f"Add/drop opens at {opening:%H:%M:%S} Amman time. Leave this window open.")
        sleep_until(opening - timedelta(seconds=args.login_early), "logging in")

    portal = Portal(username, password, args.headless)
    try:
        for attempt in range(1, 4):
            try:
                portal.full_login()
                break
            except Exception as e:
                log.warning(f"Login/navigation attempt {attempt} failed: {str(e).splitlines()[0][:200]}")
                if portal.driver and attempt == 1:
                    save_debug(portal, "login-problem")
                if attempt == 3 and args.dry_run:
                    raise
                time.sleep(5)

        if args.dry_run:
            portal.search()
            rows = portal.scan_all(wanted)
            save_debug(portal, "add-drop")
            print("\n" + "=" * 60 + "\nDRY RUN: nothing was registered\n" + "=" * 60)
            for c in courses:
                print(describe(c, rows))
                plan = [r for r in pick_candidates(c, rows) if r.seats > 0]
                print(f"   -> would try: {', '.join('section ' + r.section for r in plan) or 'nothing (no open listed section)'}")
            print("=" * 60)
            return

        sleep_until(opening - timedelta(seconds=1), "opening")
        rows = wait_for_opening(portal, wanted, args.poll, give_up)
        if not rows:
            save_debug(portal, "never-opened")
            msg = "PSUT auto-register: add links never showed up before the give-up time. Nothing was registered."
            log.error(msg)
            notify(msg)
            return

        results = register_all(portal, courses, rows, give_up, args.poll)
        save_debug(portal, "after-register")

        lines = ["PSUT auto-register summary"]
        for c in courses:
            result, said = results.get(c.course_no, ("fail", "not tried"))
            mark = {"ok": "REGISTERED", "unsure": "PROBABLY REGISTERED, check the portal", "fail": "NOT registered"}[result]
            lines.append(f"{c.course_no} {c.name}: {mark} ({said})")
        summary = "\n".join(lines)
        print("\n" + "=" * 60 + "\n" + summary + "\n" + "=" * 60)
        log.info(summary)
        notify(summary)
    finally:
        portal.quit()


if __name__ == "__main__":
    main()
