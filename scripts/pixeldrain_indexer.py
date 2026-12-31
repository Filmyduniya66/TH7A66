
import requests
import re
import json
import time
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from collections import deque
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SOURCE_FILE = BASE_DIR / "data" / "pixeldrain_sources.txt"
OUTPUT_FILE = BASE_DIR / "data" / "pixeldrain.json"

PIXEL_REGEX = re.compile(
    r"https?://(?:www\.)?pixeldrain\.(?:com|dev)/(?:u|l)/[\w-]+",
    re.I
)

HEADERS = {
    "User-Agent": "FILMYDUNIYA66-Authorized-Indexer/1.0"
}

MAX_PAGES = 100
MAX_DEPTH = 4
TIMEOUT = 15

def clean_url(url):
    return url.split("#")[0].strip()

def get_domain(url):
    return urlparse(url).netloc.lower()

def scan_site(start_url):
    domain = get_domain(start_url)
    queue = deque([(start_url, 0)])
    visited = set()
    found = {}

    session = requests.Session()
    session.headers.update(HEADERS)

    while queue and len(visited) < MAX_PAGES:
        current_url, depth = queue.popleft()
        current_url = clean_url(current_url)

        if current_url in visited:
            continue

        if get_domain(current_url) != domain:
            continue

        visited.add(current_url)

        try:
            response = session.get(
                current_url,
                timeout=TIMEOUT,
                allow_redirects=True
            )

            if get_domain(response.url) != domain:
                continue

            if response.status_code != 200:
                continue

            content_type = response.headers.get(
                "content-type", ""
            ).lower()

            if "text/html" not in content_type:
                continue

            html = response.text

            for match in PIXEL_REGEX.findall(html):
                found[match] = {
                    "pixeldrain": match,
                    "source_page": current_url,
                    "source_domain": domain
                }

            if depth >= MAX_DEPTH:
                continue

            soup = BeautifulSoup(html, "html.parser")

            for tag in soup.find_all("a", href=True):
                next_url = urljoin(current_url, tag["href"])
                next_url = clean_url(next_url)

                if get_domain(next_url) == domain:
                    if next_url not in visited:
                        queue.append((next_url, depth + 1))

            time.sleep(0.3)

        except requests.RequestException as error:
            print("Skipped:", current_url, error)

    return list(found.values())


def main():
    SOURCE_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    if not SOURCE_FILE.exists():
        SOURCE_FILE.write_text("", encoding="utf-8")

    sources = [
        line.strip()
        for line in SOURCE_FILE.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    results = {}

    for site in sources:
        if not site.startswith(("https://", "http://")):
            print("Invalid URL skipped:", site)
            continue

        print("Scanning:", site)

        for item in scan_site(site):
            results[item["pixeldrain"]] = item

    output = {
        "project": "FILMYDUNIYA66",
        "updated_at": time.strftime(
            "%Y-%m-%d %H:%M:%S UTC",
            time.gmtime()
        ),
        "total_links": len(results),
        "links": list(results.values())
    }

    OUTPUT_FILE.write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("Total Pixeldrain links:", len(results))
    print("Saved:", OUTPUT_FILE)


if __name__ == "__main__":
    main()
