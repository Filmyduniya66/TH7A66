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
    r"https?://(?:www\.)?pixeldrain\.(?:com|dev|net)/(?:u|l|api/file)/[\w-]+",
    re.I
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9"
}

DOWNLOAD_HINTS = (
    "download", "file", "link", "server", "pixel", "mirror",
    "480p", "720p", "1080p", "4k", "watch", "dl", "drive", "cloud"
)

SKIP_EXTENSIONS = (
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg",
    ".css", ".js", ".ico", ".pdf", ".zip", ".mp4", ".mkv"
)

MAX_PAGES = 100
MAX_EXTERNAL_CHECKS = 80
MAX_DEPTH = 4
TIMEOUT = 15


def clean_url(url):
    return url.split("#")[0].strip()


def get_domain(url):
    return urlparse(url).netloc.lower().removeprefix("www.")


def is_same_site(url, base_domain):
    d = get_domain(url)
    return d == base_domain or d.endswith("." + base_domain)


def looks_like_download(url, text=""):
    combined = f"{url} {text}".lower()
    return any(hint in combined for hint in DOWNLOAD_HINTS)


def extract_pixeldrain(text, source_url, domain, found):
    for match in PIXEL_REGEX.findall(text):
        found[match] = {
            "pixeldrain": match,
            "source_page": source_url,
            "source_domain": domain
        }


def scan_site(start_url):
    session = requests.Session()
    session.headers.update(HEADERS)

    # Initial check to follow mirror/www redirects
    try:
        init_res = session.get(start_url, timeout=TIMEOUT, allow_redirects=True)
        print(f"[INIT {init_res.status_code}] {start_url} -> {init_res.url} (len={len(init_res.text)})")
        if init_res.status_code != 200:
            print("Blocked or failed on start URL. Check if Cloudflare/403 is active.")
            return []
        start_url = clean_url(init_res.url)
    except requests.RequestException as error:
        print("Start URL failed:", start_url, error)
        return []

    domain = get_domain(start_url)
    queue = deque([(start_url, 0)])
    visited = set()
    external_candidates = []
    seen_external = set()
    found = {}

    while queue and len(visited) < MAX_PAGES:
        current_url, depth = queue.popleft()
        current_url = clean_url(current_url)

        if current_url in visited or not is_same_site(current_url, domain):
            continue

        if current_url.lower().endswith(SKIP_EXTENSIONS):
            continue

        visited.add(current_url)

        try:
            response = session.get(current_url, timeout=TIMEOUT, allow_redirects=True)
            print(f"[{response.status_code}] (d={depth}) {current_url}")

            # Check if URL redirected straight to Pixeldrain
            extract_pixeldrain(response.url, current_url, domain, found)

            if response.status_code != 200:
                continue

            content_type = response.headers.get("content-type", "").lower()
            if "text/html" not in content_type:
                continue

            html = response.text
            extract_pixeldrain(html, current_url, domain, found)

            if depth >= MAX_DEPTH:
                continue

            soup = BeautifulSoup(html, "html.parser")

            for tag in soup.find_all("a", href=True):
                href = tag["href"].strip()
                if href.startswith(("javascript:", "mailto:", "tel:")):
                    continue

                next_url = clean_url(urljoin(response.url, href))
                link_text = tag.get_text(" ", strip=True)

                # Direct pixeldrain match in href
                extract_pixeldrain(next_url, current_url, domain, found)

                if is_same_site(next_url, domain):
                    if next_url not in visited:
                        # Prioritize download/movie pages over menu pages
                        if looks_like_download(next_url, link_text):
                            queue.appendleft((next_url, depth + 1))
                        else:
                            queue.append((next_url, depth + 1))
                else:
                    if (
                        next_url.startswith(("http://", "https://"))
                        and next_url not in seen_external
                        and looks_like_download(next_url, link_text)
                    ):
                        seen_external.add(next_url)
                        external_candidates.append((next_url, current_url))

            time.sleep(0.3)

        except requests.RequestException as error:
            print("Skipped:", current_url, error)

    # 1-hop scan on external download/mirror pages
    print(f"Checking {min(len(external_candidates), MAX_EXTERNAL_CHECKS)} external download links...")
    for ext_url, referer in external_candidates[:MAX_EXTERNAL_CHECKS]:
        try:
            ext_res = session.get(
                ext_url,
                headers={"Referer": referer},
                timeout=TIMEOUT,
                allow_redirects=True
            )
            print(f"[EXT {ext_res.status_code}] {ext_url} -> {ext_res.url}")
            extract_pixeldrain(ext_res.url, referer, domain, found)
            if ext_res.status_code == 200:
                extract_pixeldrain(ext_res.text, ext_url, domain, found)
            time.sleep(0.3)
        except requests.RequestException as error:
            print("External skipped:", ext_url, error)

    print(f"Finished {domain}: visited={len(visited)}, found={len(found)}")
    return list(found.values())


def main():
    SOURCE_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    if not SOURCE_FILE.exists():
        SOURCE_FILE.write_text("", encoding="utf-8")

    sources = [
        line.strip()
        for line in SOURCE_FILE.read_text(encoding="utf-8").splitlines()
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
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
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
