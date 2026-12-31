import re
import logging
import time

from datetime import datetime
from dataclasses import dataclass
from zoneinfo import ZoneInfo
from typing import List, Optional, TypeVar, NewType
from urllib.parse import urlparse
from requests_cache import CachedSession
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
from tqdm import tqdm

from dateutil.parser import parse as date_parse
from dateutil.relativedelta import relativedelta


BASE = "https://www.amroutes.org"
OLD_GUID = "https://americanroutes.s3.amazonaws.com/shows/{show_id}.mp3"
NY_TZ = ZoneInfo("America/New_York")
MONTH_ABBR = {
    "JAN": 1,
    "FEB": 2,
    "MAR": 3,
    "APR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AUG": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DEC": 12,
}

T = TypeVar("T")
Html = NewType("Html", str)
Link = NewType("Link", str)

logging.basicConfig(level=logging.DEBUG)


def __flatten(matrix: List[List[T]]) -> List[T]:
    return [item for row in matrix for item in row]


# FIXME file length in bytes, reporting as zero even when in files
@dataclass
class Episode:
    title: str
    description: str
    date: datetime
    media_url: str
    url: str
    hour: int = 1
    media_size_bytes: int = 1

    def guid(self):
        show_id_hour = self.media_url.split("/")[-1][:-4]
        if self.date < datetime(
            year=2024,
            month=2,
            day=22,
            hour=0,
            minute=0,
            tzinfo=ZoneInfo("America/New_York"),
        ):
            return OLD_GUID.format(show_id=show_id_hour)
        else:
            return show_id_hour


def _append_current_month_guesses(month_links: List[Link], now: datetime) -> None:
    current_month = now.strftime("%B-%Y").lower()
    current_link_guess = Link(f"{BASE}/{current_month}")
    if current_link_guess not in month_links:
        logging.info(f"didn't find {current_link_guess} in archives. Adding it")
        month_links.append(current_link_guess)
        month_links.append(Link(f"{current_link_guess}-1"))


def _parse_year(
    html: Html, year: Optional[int] = None, cutoff: Optional[datetime] = None
) -> List[Link]:
    """Parses the {BASE}/{year} page, and returns the URLs to each month's archive page"""
    soup = BeautifulSoup(html, "html.parser")
    month_links: List[Link] = []
    for mon in soup.find_all("strong"):
        href = mon.parent.get("href")
        if not href:
            continue
        if cutoff is not None and year is not None:
            month_num = MONTH_ABBR.get(mon.get_text(strip=True).upper()[:3])
            if month_num is not None and (year, month_num) < (
                cutoff.year,
                cutoff.month,
            ):
                continue
        month_links.append(Link(f"{BASE}{href}"))
    now = datetime.now(tz=NY_TZ)
    if year is None or year == now.year:
        _append_current_month_guesses(month_links, now)
    return month_links


def parse_month(html: Html, cutoff: Optional[datetime] = None) -> List[Link]:
    soup = BeautifulSoup(html, "html.parser")
    links: List[Link] = []
    for details in soup.find_all("div", "blog-item-text"):
        if cutoff is not None:
            time_tag = details.find("time", "blog-date")
            if time_tag is not None:
                try:
                    post_date = date_parse(time_tag.get_text(strip=True)).replace(
                        tzinfo=NY_TZ
                    )
                except (ValueError, TypeError):
                    post_date = None
                if post_date is not None and post_date < cutoff:
                    continue
        links.append(
            Link(f'{BASE}{details.find("a", "blog-more-link").get("href")}')
        )
    return links


def parse_episodes(show_html: Html) -> List[Episode]:
    soup = BeautifulSoup(show_html, "html.parser")
    meta = {
        m.get("property", m.get("itemprop", m.get("name"))): m.get("content")
        for m in soup.find_all("meta")
    }
    media = [
        {
            "hour": i + 1,
            "media_url": div.get("data-url"),
            "date": date_parse(meta.get("datePublished")).replace(
                hour=i + 1,
                minute=0,
                second=0,
                microsecond=0,
                tzinfo=ZoneInfo("America/New_York"),
            ),
        }
        for i, div in enumerate(soup.find_all("div", "sqs-audio-embed"))
    ]
    params = {
        # drop the end, python style
        "title": meta.get("headline", "headline missing").replace("\xa0", " "),
        "description": re.sub(
            r"\s+",
            " ",
            meta.get("description", "description missing").replace("\n", ""),
        ),
        "url": meta.get("url"),
    }
    return [Episode(**{**m, **p}) for m, p in zip(media, [params, params])]


def _is_allowed_url(link: str) -> bool:
    parsed = urlparse(link)
    base = urlparse(BASE)
    return parsed.scheme == base.scheme and parsed.netloc == base.netloc


def _fetch_content(links: List[Link]) -> List[Html]:
    time.sleep(1)
    retry_strategy = Retry(total=4, status_forcelist=[429], backoff_factor=2)
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session = CachedSession(
        "cachedir", backend="filesystem", cache_control=True, serializer="json"
    )
    session.mount("https://", adapter)

    bodies = []
    for link in tqdm(links):
        if not _is_allowed_url(link):
            logging.warning(f"skipping disallowed url {link}")
            continue
        response = session.get(
            link,
            headers={
                "User-Agent": "Mozilla/5.0 (platform; rv:geckoversion) Gecko/geckotrail Firefox/firefoxversion"
            },
            timeout=30,
        )
        if response.status_code // 100 == 2:
            bodies.append(Html(str(response.content, "utf-8")))
        else:
            logging.warning(f"failed to fetch {link}, got status {response.status_code}")
    return bodies


def pipeline(months_back: int = 2) -> List[Episode]:
    now = datetime.now(tz=NY_TZ)
    cutoff = (now - relativedelta(months=months_back)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    years = range(cutoff.year, now.year + 1)

    month_links: List[Link] = []
    current_year_found = False
    for y in years:
        year_pages: List[Html] = _fetch_content([Link(f"{BASE}/{y}")])
        if y == now.year and year_pages:
            current_year_found = True
        for page in year_pages:
            month_links.extend(_parse_year(page, year=y, cutoff=cutoff))
    if not current_year_found:
        _append_current_month_guesses(month_links, now)
    month_links = list(dict.fromkeys(month_links))
    month_pages: List[Html] = _fetch_content(month_links)

    show_links: List[Link] = __flatten(
        [parse_month(page, cutoff=cutoff) for page in month_pages]
    )
    show_pages: List[Html] = _fetch_content(show_links)

    episodes = __flatten([parse_episodes(page) for page in show_pages])
    return [ep for ep in episodes if ep.date >= cutoff]
