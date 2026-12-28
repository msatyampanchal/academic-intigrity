"""One invented source for the end-to-end tests. The text is made up; the DOI prefix is reserved for examples."""

from datetime import date

from app.core.db import new_session
from app.integrations.pmc import Article
from app.services import sources

PASSAGES = [
    "Waterlogged soils in the invented marsh of Lower Tarn hold carbon for centuries because decay is slow without "
    "oxygen, and drainage of the marsh reverses this balance within only a few years.",
    "We counted seventeen imaginary herons along the northern dyke every morning before the tide returned to the reeds.",
]

with new_session() as db:
    sources.store(
        db,
        "pmc",
        Article(
            external_id="PMC0.1",
            title="An invented study of the Lower Tarn marsh",
            authors=["T. Example", "U. Sample"],
            published_on=date(2020, 5, 1),
            doi="10.5555/invented",
            url="https://example.org/invented",
            licence="CC BY",
            is_retracted=False,
            passages=PASSAGES,
        ),
    )
    db.commit()
