"""PubMed Central open-access articles, from the public bucket NLM publishes on Amazon S3.

Requests carry article ids only. Nothing about a manuscript is ever sent.
"""

import json
import re
import urllib.request
from dataclasses import dataclass
from datetime import date

from lxml import etree

BUCKET = "https://pmc-oa-opendata.s3.amazonaws.com/"
# Licences that allow a commercial service to copy the text. CC BY requires the attribution we store.
ALLOWED_LICENCES = {"CC0", "CC BY"}
SKIP = {"table-wrap", "fig", "disp-formula", "inline-formula", "ref-list", "supplementary-material", "code"}


@dataclass(frozen=True)
class Article:
    external_id: str  # includes the version, so a source never changes after it is stored
    title: str
    authors: list[str]
    published_on: date | None
    doi: str | None
    url: str
    licence: str
    is_retracted: bool
    passages: list[str]


def fetch(path: str) -> bytes:
    with urllib.request.urlopen(BUCKET + path, timeout=30) as response:  # noqa: S310 - fixed https host
        return response.read()


def list_ids(start_after: str, limit: int) -> list[str]:
    ids: list[str] = []
    while len(ids) < limit:
        count = min(1000, limit - len(ids))
        listing = fetch(f"?list-type=2&delimiter=/&max-keys={count}&start-after={start_after}").decode()
        page = re.findall(r"<Prefix>(PMC\d+\.\d+)/</Prefix>", listing)
        if not page:
            break
        ids += page
        start_after = f"{page[-1]}0"  # "/" sorts before "0", so this skips the folder itself
    return ids


def load(article_id: str) -> Article | None:
    """None when the licence does not allow storing the text, or there is no usable text."""
    if not re.fullmatch(r"PMC\d+\.\d+", article_id):
        raise ValueError("expected an id such as PMC10000019.1")
    meta = json.loads(fetch(f"{article_id}/{article_id}.json"))
    if meta["license_code"] not in ALLOWED_LICENCES or meta["is_historical_ocr"]:
        return None
    return parse(fetch(f"{article_id}/{article_id}.xml"), meta, article_id)


def parse(xml: bytes, meta: dict, article_id: str) -> Article | None:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    root = etree.fromstring(xml, parser)
    front = root.find("front/article-meta")
    passages = [
        text
        for part in (*root.iterfind("front/article-meta/abstract"), *root.iterfind("body"))
        for p in part.iter("p")
        if not any(a.tag in SKIP or a.tag == "p" for a in p.iterancestors()) and len(text := _text(p).strip()) > 40
    ]
    if front is None or not passages:
        return None
    title = front.find("title-group/article-title")
    return Article(
        external_id=article_id,
        title=(_text(title).strip() if title is not None else "") or meta["title"] or "Untitled",
        authors=[
            " ".join(filter(None, (n.findtext("given-names"), n.findtext("surname"))))
            for n in front.iterfind("contrib-group/contrib[@contrib-type='author']/name")
        ],
        published_on=_earliest_date(front),
        doi=meta["doi"],
        url=f"https://pmc.ncbi.nlm.nih.gov/articles/{article_id.partition('.')[0]}/",
        licence=meta["license_code"],
        is_retracted=bool(meta["is_retracted"]),
        passages=passages,
    )


def _text(node: etree._Element) -> str:
    out = node.text or ""
    for child in node:
        if isinstance(child.tag, str) and child.tag not in SKIP:
            out += _text(child)
        out += child.tail or ""
    return re.sub(r"\s+", " ", out)


def _earliest_date(front: etree._Element) -> date | None:
    dates = []
    for node in front.iterfind("pub-date"):
        try:
            dates.append(
                date(
                    int(node.findtext("year", "")),
                    int(node.findtext("month") or 1),
                    int(node.findtext("day") or 1),
                )
            )
        except ValueError:
            continue  # no year, or a season instead of a month
    return min(dates, default=None)
