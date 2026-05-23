
import csv
import time
import random
import logging
from dataclasses import dataclass, fields, astuple

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

BASE_URL    = "https://www.ambitionbox.com"
LIST_URL    = "https://www.ambitionbox.com/list-of-companies?page={page}"
PAGES       = 5          # how many listing pages to scrape
DELAY_MIN   = 3.0        # min seconds between page loads
DELAY_MAX   = 6.0        # max seconds between page loads
OUTPUT_CSV  = "ambitionbox_companies.csv"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

@dataclass
class Company:
    company_name:      str = "N/A"
    profile_url:       str = "N/A"
    overall_rating:    str = "N/A"
    total_reviews:     str = "N/A"
    industry:          str = "N/A"
    company_type:      str = "N/A"
    headquarters:      str = "N/A"
    founded:           str = "N/A"
    description:       str = "N/A"
    work_life_balance: str = "N/A"
    salary_benefits:   str = "N/A"
    job_security:      str = "N/A"
    company_culture:   str = "N/A"
    skill_development: str = "N/A"
    promotions:        str = "N/A"
    work_satisfaction: str = "N/A"


COLUMNS = [f.name for f in fields(Company)]


def make_driver() -> webdriver.Chrome:
    """Create a headless Chrome driver that looks like a real browser."""
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("useAutomationExtension", False)
    opts.add_argument("--window-size=1920,1080")
    opts.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
    service = Service(ChromeDriverManager().install())
    driver  = webdriver.Chrome(service=service, options=opts)

    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"},
    )
    return driver


def load_page(driver: webdriver.Chrome, url: str, wait_css: str = None, timeout: int = 15) -> BeautifulSoup:
    """
    Load a URL in Selenium, wait for JS to render, return BeautifulSoup of
    the fully-rendered page. Returns an empty soup on failure.
    """
    try:
        driver.get(url)
        if wait_css:
            WebDriverWait(driver, timeout).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, wait_css))
            )
        else:
            
            WebDriverWait(driver, timeout).until(
                lambda d: d.execute_script("return document.readyState") == "complete"
            )
            time.sleep(2)   
        return BeautifulSoup(driver.page_source, "html.parser")
    except Exception as e:
        log.warning(f"Failed to load {url}: {e}")
        return BeautifulSoup("", "html.parser")


def sleep():
    t = random.uniform(DELAY_MIN, DELAY_MAX)
    log.debug(f"Sleeping {t:.1f}s")
    time.sleep(t)


def scrape_listing_page(driver: webdriver.Chrome, page: int) -> list[tuple[str, str]]:
    """
    Return list of (company_name, profile_url) from one listing page.

    AmbitionBox listing cards (as of 2024-25):
      <div class="company-card">
        <h2 class="company-name">Infosys</h2>
        <a href="/overview/infosys-overview">...</a>
    """
    url = LIST_URL.format(page=page)
    log.info(f"Listing page {page}: {url}")

    soup = load_page(driver, url, wait_css="[class*='company-card'], [class*='companyCard']")

    companies: list[tuple[str, str]] = []
    seen = set()

    card_selectors = [
        "div[class*='company-card']",
        "div[class*='companyCard']",
        "div[class*='CompanyCard']",
        "li[class*='company']",
    ]

    cards = []
    for sel in card_selectors:
        cards = soup.select(sel)
        if cards:
            log.info(f"  Matched selector: {sel!r} → {len(cards)} cards")
            break

    if not cards:
  
        log.warning("  No card container found; falling back to anchor scan")
        links = soup.select("a[href*='-overview']")
        for a in links:
            href = a.get("href", "").strip()
            full_url = href if href.startswith("http") else BASE_URL + href
            if full_url in seen:
                continue
            seen.add(full_url)
            name = a.get_text(" ", strip=True)[:80] or "Unknown"
            companies.append((name, full_url))
        return companies

    for card in cards:
 
        name_el = (
            card.select_one("h2[class*='name'], h3[class*='name'], "
                            "[class*='company-name'], [class*='companyName']")
            or card.find(["h2", "h3"])
        )
        name = name_el.get_text(strip=True) if name_el else "Unknown"

        link_el = card.select_one("a[href*='-overview'], a[href*='/overview/']")
        if not link_el:
            link_el = card.find("a", href=True)
        if not link_el:
            continue

        href = link_el["href"].strip()
        full_url = href if href.startswith("http") else BASE_URL + href
        if full_url in seen:
            continue
        seen.add(full_url)
        companies.append((name, full_url))

    log.info(f"  Found {len(companies)} companies on page {page}")
    return companies

def safe_text(el) -> str:
    return el.get_text(" ", strip=True) if el else "N/A"


def find_by_keywords(soup: BeautifulSoup, keywords: list[str], tag: str = None) -> str:
   
    for el in soup.find_all(tag or True, string=lambda s: s and any(k.lower() in s.lower() for k in keywords)):

        for candidate in [el.next_sibling, el.find_next_sibling(), el.parent]:
            if candidate and hasattr(candidate, "get_text"):
                val = candidate.get_text(strip=True)
                if val and val.lower() not in [k.lower() for k in keywords]:
                    return val[:150]
    return "N/A"


def extract_sub_ratings(soup: BeautifulSoup) -> dict:
    
    result = {
        "work_life_balance": "N/A",
        "salary_benefits":   "N/A",
        "job_security":      "N/A",
        "company_culture":   "N/A",
        "skill_development": "N/A",
        "promotions":        "N/A",
        "work_satisfaction": "N/A",
    }

    keyword_map = {
        "work_life_balance": ["work life", "work-life", "worklife"],
        "salary_benefits":   ["salary", "benefits", "pay"],
        "job_security":      ["job security", "security"],
        "company_culture":   ["culture", "environment"],
        "skill_development": ["skill", "learning", "growth"],
        "promotions":        ["promotion", "appraisal"],
        "work_satisfaction": ["satisfaction", "work satisfaction"],
    }


    containers = soup.select(
        "[class*='rating'], [class*='Rating'], "
        "[class*='ratingBar'], [class*='criteria']"
    )

    for container in containers:
        text_lower = container.get_text(" ", strip=True).lower()

        for field, keywords in keyword_map.items():
            if result[field] != "N/A":
                continue  
            if not any(kw in text_lower for kw in keywords):
                continue

            for child in container.find_all(True):
                t = child.get_text(strip=True)
                try:
                    val = float(t)
                    if 0 < val <= 5:
                        result[field] = str(val)
                        break
                except ValueError:
                    pass

    return result


def scrape_profile(driver: webdriver.Chrome, name: str, url: str) -> Company:
    """Visit a company profile page and extract all fields."""
    log.info(f"  Profile: {name}")
    c = Company(company_name=name, profile_url=url)

    soup = load_page(
        driver, url,
        wait_css="[class*='companyRate'], [class*='rating'], [class*='companyDetail']"
    )
    if not soup.find("body"):
        return c

    
    for sel in [
        "[class*='companyRating'] span",
        "[class*='ratingNumber']",
        "[class*='overallRating']",
        "[class*='company-rating']",
        "span[class*='rating']",
    ]:
        el = soup.select_one(sel)
        if el:
            t = el.get_text(strip=True)
            try:
                float(t)   # valid number?
                c.overall_rating = t
                break
            except ValueError:
                pass


    for sel in [
        "[class*='reviewCount']",
        "[class*='totalReview']",
        "a[href*='reviews']",
        "[class*='reviews-count']",
    ]:
        el = soup.select_one(sel)
        if el:
            t = el.get_text(strip=True)
            if any(ch.isdigit() for ch in t):
                c.total_reviews = t
                break

    if c.total_reviews == "N/A":
        for tag in soup.find_all(string=lambda s: s and "review" in s.lower()):
            parent_text = tag.parent.get_text(strip=True) if tag.parent else ""
            if any(ch.isdigit() for ch in parent_text) and len(parent_text) < 60:
                c.total_reviews = parent_text
                break

    for sel in [
        "[class*='industry']",
        "[class*='Industry']",
        "a[href*='industry']",
        "a[href*='/companies/']",
    ]:
        el = soup.select_one(sel)
        if el:
            c.industry = el.get_text(strip=True)[:100]
            break


    for sel in ["[class*='companyType']", "[class*='company-type']", "[class*='ownership']"]:
        el = soup.select_one(sel)
        if el:
            c.company_type = el.get_text(strip=True)[:80]
            break


    for sel in ["[class*='headquarter']", "[class*='location']", "[class*='city']"]:
        el = soup.select_one(sel)
        if el:
            t = el.get_text(strip=True)
            if t and len(t) < 100:
                c.headquarters = t
                break


    for sel in ["[class*='founded']", "[class*='Founded']", "[class*='established']"]:
        el = soup.select_one(sel)
        if el:
            c.founded = el.get_text(strip=True)[:20]
            break


    for sel in [
        "[class*='aboutSection']",
        "[class*='companyAbout']",
        "[class*='about-section']",
        "[class*='description']",
        "section[class*='about']",
        "div[class*='about']",
    ]:
        el = soup.select_one(sel)
        if el:
            text = el.get_text(" ", strip=True)
            if len(text) > 30:
                c.description = text[:600]
                break


    sub = extract_sub_ratings(soup)
    c.work_life_balance = sub["work_life_balance"]
    c.salary_benefits   = sub["salary_benefits"]
    c.job_security      = sub["job_security"]
    c.company_culture   = sub["company_culture"]
    c.skill_development = sub["skill_development"]
    c.promotions        = sub["promotions"]
    c.work_satisfaction = sub["work_satisfaction"]

    return c


def save_csv(companies: list[Company], path: str):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for co in companies:
            w.writerow(astuple(co))
    log.info(f"Saved {len(companies)} rows → '{path}'")


def main():
    log.info("=" * 55)
    log.info("AmbitionBox Scraper (Selenium)  —  Starting")
    log.info("=" * 55)

    driver = make_driver()
    log.info("Browser started (headless Chrome)")


    load_page(driver, BASE_URL)
    sleep()

    all_listings: list[tuple[str, str]] = []
    seen_urls: set[str] = set()


    for page in range(1, PAGES + 1):
        listings = scrape_listing_page(driver, page)
        for name, url in listings:
            if url not in seen_urls:
                seen_urls.add(url)
                all_listings.append((name, url))
        sleep()

    log.info(f"Total unique companies found: {len(all_listings)}")

    if not all_listings:
        log.error("No companies collected from listing pages.")
        log.error("The site may have changed structure — check page source manually.")
        driver.quit()
        return


    results: list[Company] = []
    total = len(all_listings)
    for i, (name, url) in enumerate(all_listings, 1):
        log.info(f"[{i}/{total}] {name}")
        company = scrape_profile(driver, name, url)
        results.append(company)
        sleep()

    driver.quit()
    log.info("Browser closed")


    save_csv(results, OUTPUT_CSV)


    filled = sum(1 for c in results if c.overall_rating != "N/A")
    log.info(f"Profiles with rating data: {filled}/{len(results)}")
    log.info("Done!")


if __name__ == "__main__":
    main()