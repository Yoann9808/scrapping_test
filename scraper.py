"""
Scraper for architectes-pour-tous.fr - projets listing
Extracts project cards and saves results to JSON + CSV
"""

import json
import csv
import time
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup

BASE_URL = (
    "https://www.architectes-pour-tous.fr/architectes-pour-tous/projets"
    "?field_geolocation_2%5Blocality%5D=France"
    "&field_geolocation_2%5Bselected%5D=96416496"
    "&field_geolocation_2%5Bdistance%5D%5Bfrom%5D=102"
    "&field_geolocation_2%5Bvalue%5D=48.6443057%2C2.7537863"
    "&search_api_fulltext="
)


def parse_projects(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    projects = []

    # Try common Drupal view card selectors
    cards = (
        soup.select(".views-row")
        or soup.select(".view-content .node")
        or soup.select("article")
        or soup.select(".project-card")
        or soup.select(".card")
    )

    print(f"  Found {len(cards)} card elements")

    for card in cards:
        project = {}

        # Title
        title_el = card.select_one("h2, h3, h4, .views-field-title, .node__title")
        if title_el:
            project["title"] = title_el.get_text(strip=True)

        # Link
        link_el = card.select_one("a[href]")
        if link_el:
            href = link_el["href"]
            if href.startswith("/"):
                href = "https://www.architectes-pour-tous.fr" + href
            project["url"] = href

        # Image
        img_el = card.select_one("img")
        if img_el:
            project["image"] = img_el.get("src", "")

        # Description / body
        desc_el = card.select_one(
            ".field--name-body, .field--name-field-description, .views-field-body, p"
        )
        if desc_el:
            project["description"] = desc_el.get_text(strip=True)

        # Location
        loc_el = card.select_one(
            ".field--name-field-ville, .field--name-field-adresse, "
            ".views-field-field-ville, [class*='location'], [class*='adresse']"
        )
        if loc_el:
            project["location"] = loc_el.get_text(strip=True)

        # Architect name
        arch_el = card.select_one(
            ".field--name-field-architecte, .views-field-field-architecte, "
            "[class*='architecte']"
        )
        if arch_el:
            project["architect"] = arch_el.get_text(strip=True)

        # Capture all text fields as fallback
        if not project.get("title"):
            project["raw_text"] = card.get_text(separator=" | ", strip=True)[:300]

        if project:
            projects.append(project)

    return projects


def get_next_page_url(html: str, current_url: str) -> str | None:
    soup = BeautifulSoup(html, "lxml")
    next_link = soup.select_one(
        "a[rel='next'], .pager__item--next a, li.next a, .pagination .next a"
    )
    if next_link and next_link.get("href"):
        href = next_link["href"]
        if href.startswith("/"):
            return "https://www.architectes-pour-tous.fr" + href
        if href.startswith("http"):
            return href
    return None


def scrape_all() -> list[dict]:
    all_projects = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        )

        url = BASE_URL
        page_num = 1

        while url:
            print(f"Scraping page {page_num}: {url[:80]}...")
            page.goto(url, wait_until="networkidle", timeout=30000)

            # Wait for content to load
            time.sleep(2)
            html = page.content()

            projects = parse_projects(html)
            if not projects:
                print("  No projects found — dumping page structure for debug")
                soup = BeautifulSoup(html, "lxml")
                # Print top-level classes to help identify the right selector
                main = soup.select_one("main, #main, .main-container, .view-content")
                if main:
                    print("  Main content classes found:")
                    for el in main.find_all(True, limit=20):
                        if el.get("class"):
                            print(f"    <{el.name}> class={el['class']}")
                break

            all_projects.extend(projects)
            print(f"  Collected {len(projects)} projects (total: {len(all_projects)})")

            next_url = get_next_page_url(html, url)
            if next_url == url:
                break
            url = next_url
            page_num += 1
            time.sleep(1)

        browser.close()

    return all_projects


def save_results(projects: list[dict]):
    # JSON
    with open("projets.json", "w", encoding="utf-8") as f:
        json.dump(projects, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(projects)} projects to projets.json")

    # CSV
    if projects:
        keys = list(projects[0].keys())
        with open("projets.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(projects)
        print(f"Saved {len(projects)} projects to projets.csv")


if __name__ == "__main__":
    projects = scrape_all()
    if projects:
        save_results(projects)
    else:
        print("No data collected. Check the debug output above to adjust selectors.")
