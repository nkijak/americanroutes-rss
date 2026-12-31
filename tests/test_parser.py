from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from crawler import parser
import pytest


TZINFO = ZoneInfo("America/New_York")


# TODO freezegun to keep date in 2024
def test_parse_year():
    with open("tests/data/year.html", "rb") as html:
        data = html.read()

    actual = parser.__parse_year(data)
    expected = [
        f"https://amroutes.org{link}"
        for link in ["/blog-3-1", "/feb-2024", "/march-2024", "/april-2024"]
    ]

    assert actual == expected


def test_parse_month():
    with open("tests/data/month.html") as html:
        actual = parser.parse_month(html)
    expected = [
        "https://amroutes.org/march-2024/blog-post-title-one-dae5b-7txxs-r522b-k9ggb-2nwpd-5xxmj-zmwdy-gd6fr",
        "https://amroutes.org/march-2024/blog-post-title-one-dae5b-7txxs-r522b-k9ggb-2nwpd-5xxmj-zmwdy",
        "https://amroutes.org/march-2024/blog-post-title-one-dae5b-7txxs-r522b-k9ggb-2nwpd-5xxmj",
        "https://amroutes.org/march-2024/blog-post-title-one-dae5b-7txxs-r522b-k9ggb-2nwpd",
    ]
    assert actual == expected


def test_parse_episodes():
    with open("tests/data/show.html") as html:
        actual = parser.parse_episodes(html.read())
    description = "Easter weekend is a time for reflection and family, and our guests certainly fit the bill. Donald Harrison, Jr. is a saxophone player and New Orleans native. Harrison’s ties to New Orleans run deep, musically and culturally. Wendell and Sherman Holmes, plus longtime friend Popsy Dixon made up the Holmes Brothers, a vocal group best known for putting their personal stamp on blues, gospel, country, pop and more. We revisit our conversation with the brothers about the transition from Christ Church, Virginia to New York and back again to home and family."
    url = "https://www.amroutes.org/march-2024/blog-post-title-one-dae5b-7txxs-r522b-k9ggb-2nwpd-5xxmj-zmwdy-gd6fr"
    assert actual == [
        parser.Episode(
            "EASTER WITH DONALD HARRISON, JR. AND HOLMES BROTHERS",
            description=description,
            date=datetime(2024, 3, 27, 1, tzinfo=TZINFO),
            media_url="https://static1.squarespace.com/static/6608b67820a1e41cb804e883/t/661462d1874dbd05be7c70a1/1712612173403/2413_01.mp3/original/2413_01.mp3",
            url=url,
            hour=1,
        ),
        parser.Episode(
            "EASTER WITH DONALD HARRISON, JR. AND HOLMES BROTHERS",
            description=description,
            date=datetime(2024, 3, 27, 2, tzinfo=TZINFO),
            media_url="https://static1.squarespace.com/static/6608b67820a1e41cb804e883/t/661463743c3afb2d49e2c0d4/1712612330757/2413_02.mp3/original/2413_02.mp3",
            url=url,
            hour=2,
        ),
    ]


def test_old_guid_generation():
    eps = parser.Episode(
        "title",
        description="whatever",
        date=datetime(2024, 2, 21, 2, tzinfo=TZINFO),
        media_url="https://static1.squarespace.com/static/6608b67820a1e41cb804e883/t/661463743c3afb2d49e2c0d4/1712612330757/2413_02.mp3/original/2413_02.mp3",
        url="whatever",
        hour=2,
    )
    expected = "https://americanroutes.s3.amazonaws.com/shows/2413_02.mp3"
    assert eps.guid() == expected


# TODO test caching of fetch method
@pytest.mark.skip("Replace this with __fetch_content cache test")
def test_show_details_cache():
    actual = parser.show_details(
        Path("tests"), "https://whatever/archives/data/show_detail.json", 1
    )
    expected = parser.Episode(
        "Making Music on Records & Excavating Shellac",
        description="We're spinning jazz, country, blues, pop and roots music heard locally and globally for over a century on records and later on jukeboxes, in cafes, barrooms and juke joints. We'll hear June Carter and Johnny Cash, New Orleans' jazzmen Kermit Ruffins and Danny Barker, Robert Johnson, and the Rolling Stones...then and now. Plus we'll travel the world from earlier in the 20th century in search of rare music on 78s as dug up by sonic researcher, <b>Jonathan Ward</b>, for his collection, \"Excavated Shellac: An Alternate History of the Worlds Music.\"\n",
        date=datetime(2024, 1, 24, 1, tzinfo=TZINFO),
        media_url="https://americanroutes.s3.amazonaws.com/shows/2404_01.mp3",
        url="http://americanroutes.wwno.org/archives/show/1368/",
    )
    assert actual == expected


def test_parse_year_filters_before_cutoff(monkeypatch):
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2024, 4, 15, tzinfo=tz)

    monkeypatch.setattr(parser, "datetime", FixedDatetime)
    with open("tests/data/year.html", "rb") as html:
        data = html.read()

    actual = parser._parse_year(
        data, year=2024, cutoff=datetime(2024, 3, 15, tzinfo=TZINFO)
    )
    assert actual == [
        f"{parser.BASE}/march-2024",
        f"{parser.BASE}/april-2024",
    ]


def test_parse_year_previous_year_skips_current_month_guess(monkeypatch):
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2025, 1, 15, tzinfo=tz)

    monkeypatch.setattr(parser, "datetime", FixedDatetime)
    html = '<a href="/nov-2024"><strong>NOV</strong></a><a href="/dec-2024"><strong>DEC</strong></a>'

    actual = parser._parse_year(
        html, year=2024, cutoff=datetime(2024, 11, 15, tzinfo=TZINFO)
    )
    assert actual == [
        f"{parser.BASE}/nov-2024",
        f"{parser.BASE}/dec-2024",
    ]


def test_parse_month_filters_before_cutoff():
    with open("tests/data/month.html") as html:
        actual = parser.parse_month(
            html.read(), cutoff=datetime(2024, 3, 20, tzinfo=TZINFO)
        )
    expected = [
        f"{parser.BASE}/march-2024/blog-post-title-one-dae5b-7txxs-r522b-k9ggb-2nwpd-5xxmj-zmwdy-gd6fr",
        f"{parser.BASE}/march-2024/blog-post-title-one-dae5b-7txxs-r522b-k9ggb-2nwpd-5xxmj-zmwdy",
    ]
    assert actual == expected


def test_pipeline_rolling_two_month_window(monkeypatch):
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 30, 12, 0, tzinfo=tz)

    fetched_batches = []

    def fake_fetch(links):
        fetched_batches.append(links)
        if links == [f"{parser.BASE}/2026"]:
            return [
                '<a href="/sep-2026"><strong>SEP</strong></a>'
                '<a href="/oct-2026"><strong>OCT</strong></a>'
                '<a href="/dec-2026"><strong>DEC</strong></a>'
            ]
        if any(link.endswith("/oct-2026") for link in links):
            return [
                '<div class="blog-item-text">'
                '<time class="blog-date">10/28/26</time>'
                '<a class="blog-more-link" href="/oct-2026/old">Read More</a>'
                "</div>"
                '<div class="blog-item-text">'
                '<time class="blog-date">10/30/26</time>'
                '<a class="blog-more-link" href="/oct-2026/boundary">Read More</a>'
                "</div>"
                '<div class="blog-item-text">'
                '<a class="blog-more-link" href="/oct-2026/no-date">Read More</a>'
                "</div>"
            ]
        return ["old-ep", "boundary-ep", "new-ep"]

    def fake_parse_episodes(page):
        dates = {
            "old-ep": datetime(2026, 10, 29, 1, tzinfo=TZINFO),
            "boundary-ep": datetime(2026, 10, 30, 1, tzinfo=TZINFO),
            "new-ep": datetime(2026, 12, 23, 1, tzinfo=TZINFO),
        }
        return [
            parser.Episode(
                title=page,
                description="",
                date=dates[page],
                media_url=f"https://example.com/{page}.mp3",
                url=f"{parser.BASE}/{page}",
            )
        ]

    monkeypatch.setattr(parser, "datetime", FixedDatetime)
    monkeypatch.setattr(parser, "_fetch_content", fake_fetch)
    monkeypatch.setattr(parser, "parse_episodes", fake_parse_episodes)

    episodes = parser.pipeline()

    assert fetched_batches[0] == [f"{parser.BASE}/2026"]
    assert fetched_batches[1] == [
        f"{parser.BASE}/oct-2026",
        f"{parser.BASE}/dec-2026",
        f"{parser.BASE}/december-2026",
        f"{parser.BASE}/december-2026-1",
    ]
    assert fetched_batches[2] == [
        f"{parser.BASE}/oct-2026/boundary",
        f"{parser.BASE}/oct-2026/no-date",
    ]
    assert [ep.title for ep in episodes] == ["boundary-ep", "new-ep"]


def test_pipeline_year_boundary_and_missing_current_year_page(monkeypatch):
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 1, 2, 12, 0, tzinfo=tz)

    fetched_batches = []

    def fake_fetch(links):
        fetched_batches.append(links)
        if links == [f"{parser.BASE}/2026"]:
            return [
                '<a href="/oct-2026"><strong>OCT</strong></a>'
                '<a href="/nov-2026"><strong>NOV</strong></a>'
                '<a href="/dec-2026"><strong>DEC</strong></a>'
            ]
        if links == [f"{parser.BASE}/2027"]:
            return []
        return []

    monkeypatch.setattr(parser, "datetime", FixedDatetime)
    monkeypatch.setattr(parser, "_fetch_content", fake_fetch)

    episodes = parser.pipeline()

    assert fetched_batches[0] == [f"{parser.BASE}/2026"]
    assert fetched_batches[1] == [f"{parser.BASE}/2027"]
    assert fetched_batches[2] == [
        f"{parser.BASE}/nov-2026",
        f"{parser.BASE}/dec-2026",
        f"{parser.BASE}/january-2027",
        f"{parser.BASE}/january-2027-1",
    ]
    assert episodes == []
