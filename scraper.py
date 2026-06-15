"""
Scraper for architectes-pour-tous.fr - projets listing
Extracts project cards and saves results to JSON + CSV
"""

import json
import csv
import time
import requests
from bs4 import BeautifulSoup

BASE_URL = (
    "https://www.architectes-pour-tous.fr/architectes-pour-tous/projets"
    "?field_geolocation_2%5Blocality%5D=France"
    "&field_geolocation_2%5Bselected%5D=96416496"
    "&field_geolocation_2%5Bdistance%5D%5Bfrom%5D=102"
    "&field_geolocation_2%5Bvalue%5D=48.6443057%2C2.7537863"
    "&search_api_fulltext="
    "&f%5B0%5D=carte_projets_facet_type_projet%3A4353"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-User": "?1",
}


def parse_projects(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    projects = []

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

        title_el = card.select_one("h2, h3, h4, .views-field-title, .node__title")
        if title_el:
            project["title"] = title_el.get_text(strip=True)

        link_el = card.select_one("a[href]")
        if link_el:
            href = link_el["href"]
            if href.startswith("/"):
                href = "https://www.architectes-pour-tous.fr" + href
            project["url"] = href

        img_el = card.select_one("img")
        if img_el:
            src = img_el.get("src", "")
            if src.startswith("/"):
                src = "https://www.architectes-pour-tous.fr" + src
            project["image"] = src

        desc_el = card.select_one(
            ".field--name-body, .field--name-field-description, .views-field-body, p"
        )
        if desc_el:
            project["description"] = desc_el.get_text(strip=True)

        loc_el = card.select_one(
            ".field--name-field-ville, .field--name-field-adresse, "
            ".views-field-field-ville, [class*='location'], [class*='adresse']"
        )
        if loc_el:
            project["location"] = loc_el.get_text(strip=True)

        arch_el = card.select_one(
            ".field--name-field-architecte, .views-field-field-architecte, "
            "[class*='architecte']"
        )
        if arch_el:
            project["architect"] = arch_el.get_text(strip=True)

        if not project.get("title"):
            project["raw_text"] = card.get_text(separator=" | ", strip=True)[:300]

        if project:
            projects.append(project)

    return projects


def get_next_page_url(html: str) -> str | None:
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


def debug_structure(html: str):
    soup = BeautifulSoup(html, "lxml")
    print(f"  Page title: {soup.title}")
    # Print all elements with classes from body
    body = soup.find("body")
    if body:
        for el in body.find_all(True, limit=40):
            cls = el.get("class")
            if cls:
                print(f"    <{el.name}> class={cls}")


def scrape_all() -> list[dict]:
    all_projects = []
    session = requests.Session()
    session.headers.update(HEADERS)

    # Warm up: visit homepage to get cookies
    print("Visiting homepage to get cookies...")
    home = session.get("https://www.architectes-pour-tous.fr/", timeout=30)
    print(f"  Homepage status: {home.status_code}, cookies: {dict(session.cookies)}")
    time.sleep(1)

    url = BASE_URL
    page_num = 1

    while url:
        print(f"Scraping page {page_num}: {url[:100]}...")
        resp = session.get(
            url,
            timeout=30,
            headers={"Referer": "https://www.architectes-pour-tous.fr/"},
        )
        print(f"  Status: {resp.status_code}")

        if resp.status_code != 200:
            print(f"  Error: {resp.status_code}")
            with open(f"debug_page{page_num}.html", "w", encoding="utf-8") as f:
                f.write(resp.text)
            break

        html = resp.text

        projects = parse_projects(html)
        if not projects:
            print("  No projects found — dumping page structure for debug")
            debug_structure(html)
            with open(f"debug_page{page_num}.html", "w", encoding="utf-8") as f:
                f.write(html)
            print(f"  Raw HTML saved to debug_page{page_num}.html")
            break

        all_projects.extend(projects)
        print(f"  Collected {len(projects)} projects (total: {len(all_projects)})")

        next_url = get_next_page_url(html)
        if not next_url or next_url == url:
            break
        url = next_url
        page_num += 1
        time.sleep(1)

    return all_projects


def save_results(projects: list[dict]):
    with open("projets.json", "w", encoding="utf-8") as f:
        json.dump(projects, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(projects)} projects to projets.json")

    if projects:
        keys = list({k for p in projects for k in p.keys()})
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
        print("No data collected. Check debug HTML files for selector hints.")
