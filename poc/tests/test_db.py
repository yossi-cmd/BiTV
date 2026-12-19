from pathlib import Path

from bitv_poc.db import connect, count_titles, get_title_by_tmdb, upsert_title


def test_upsert_and_deduplicate(tmp_path: Path) -> None:
    conn = connect(tmp_path / "test.db")
    record = {
        "media_type": "tv",
        "tmdb_id": 1396,
        "imdb_id": "tt0903747",
        "title": "שובר שורות",
        "original_title": "Breaking Bad",
        "year": 2008,
        "overview": "A chemistry teacher.",
        "poster_path": "/poster.jpg",
        "backdrop_path": "/backdrop.jpg",
        "vote_average": 8.9,
        "payload": {"genres": ["Drama"]},
    }
    first_id = upsert_title(conn, record)
    second_id = upsert_title(conn, {**record, "title": "Breaking Bad"})
    assert first_id == second_id
    assert count_titles(conn) == 1
    row = get_title_by_tmdb(conn, "tv", 1396)
    assert row is not None
    assert row["imdb_id"] == "tt0903747"
    assert row["title"] == "Breaking Bad"
