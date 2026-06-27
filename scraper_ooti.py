"""
Scraper for ooti.co/fr - blog articles, white papers, testimonials, case studies
Extracts: title, description, link → saves to ooti_content.csv
"""

import csv
import time
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup

BASE_DOMAIN = "https://www.ooti.co"

CONTENT_SECTIONS = [
    {"url": "https://www.ooti.co/fr/blog", "type": "article"},
    {"url": "https://www.ooti.co/fr/ressources", "type": "ressource"},
    {"url": "https://www.ooti.co/fr/temoignages", "type": "temoignage"},
    {"url": "https://www.ooti.co/fr/etudes-de-cas", "type": "etude_de_cas"},
]


def extract_cards(html: str, section_type: str, page_url: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    results = []

    # Generic card selectors – ooti uses a React/Next.js frontend
    cards = (
        soup.select("article")
        or soup.select(".blog-card, .resource-card, .testimonial-card, .case-study-card")
        or soup.select("[class*='card']")
        or soup.select("[class*='post']")
        or soup.select("[class*='article']")
        or soup.select("[class*='item']")
    )

    # Fallback: anchor blocks that look like content entries
    if not cards:
        cards = [
            a.parent for a in soup.select("a[href]")
            if a.find("h2") or a.find("h3") or a.find("h4")
        ]

    seen_links = set()

    for card in cards:
        item = {"type": section_type}

        # Title
        title_el = card.select_one("h1, h2, h3, h4, [class*='title'], [class*='heading']")
        if title_el:
            item["title"] = title_el.get_text(strip=True)

        # Description – meta description, excerpt, or first <p>
        desc_el = card.select_one(
            "[class*='excerpt'], [class*='description'], [class*='summary'], "
            "[class*='intro'], p"
        )
        if desc_el:
            item["description"] = desc_el.get_text(strip=True)[:300]

        # Link
        link_el = card.select_one("a[href]")
        if link_el:
            href = link_el["href"]
            if href.startswith("/"):
                href = BASE_DOMAIN + href
            if not href.startswith("http"):
                continue
            item["link"] = href

        if not item.get("title") or not item.get("link"):
            continue
        if item["link"] in seen_links:
            continue
        seen_links.add(item["link"])
        results.append(item)

    return results


def get_next_page(html: str, current_url: str) -> str | None:
    soup = BeautifulSoup(html, "lxml")
    next_el = soup.select_one(
        "a[rel='next'], [class*='next'] a, [aria-label='Next'] a, "
        "[aria-label='Suivant'] a, .pagination a[href]:last-child"
    )
    if next_el and next_el.get("href"):
        href = next_el["href"]
        if href.startswith("/"):
            return BASE_DOMAIN + href
        if href.startswith("http"):
            return href
    return None


def scrape_section(page, section: dict) -> list[dict]:
    all_items = []
    url = section["url"]
    section_type = section["type"]
    page_num = 1

    while url:
        print(f"  [{section_type}] page {page_num}: {url}")
        try:
            page.goto(url, wait_until="networkidle", timeout=30000)
            time.sleep(2)
        except Exception as e:
            print(f"  Error loading {url}: {e}")
            break

        html = page.content()
        items = extract_cards(html, section_type, url)

        if not items and page_num == 1:
            # Debug: print top classes to help diagnose
            soup = BeautifulSoup(html, "lxml")
            print(f"  No items found on {url}. Top elements:")
            for el in soup.find_all(True, limit=30):
                if el.get("class"):
                    print(f"    <{el.name}> class={' '.join(el['class'])}")
            break

        all_items.extend(items)
        print(f"  → {len(items)} items found (total: {len(all_items)})")

        next_url = get_next_page(html, url)
        if not next_url or next_url == url:
            break
        url = next_url
        page_num += 1
        time.sleep(1)

    return all_items


def scrape_ooti() -> list[dict]:
    all_items = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            executable_path="/opt/pw-browsers/chromium-1194/chrome-linux/chrome",
        )
        page = browser.new_page(
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        )

        for section in CONTENT_SECTIONS:
            items = scrape_section(page, section)
            all_items.extend(items)

        browser.close()

    return all_items


def save_csv(items: list[dict], filename: str = "ooti_content.csv"):
    if not items:
        print("Nothing to save.")
        return
    fields = ["type", "title", "description", "link"]
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(items)
    print(f"\nSaved {len(items)} items to {filename}")


if __name__ == "__main__":
    items = scrape_ooti()
    save_csv(items)
