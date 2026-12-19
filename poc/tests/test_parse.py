from bitv_poc.parse import parse_media_text


def test_parse_english_episode_filename() -> None:
    parsed = parse_media_text("Breaking.Bad.S01E01.1080p.mkv")
    assert parsed.season == 1
    assert parsed.episode == 1
    assert parsed.quality == "1080p"
    assert "Breaking Bad" in parsed.title_guess


def test_parse_hebrew_season_episode() -> None:
    parsed = parse_media_text("שובר שורות עונה 2 פרק 5")
    assert parsed.season == 2
    assert parsed.episode == 5


def test_parse_year() -> None:
    parsed = parse_media_text("Inception (2010) 720p")
    assert parsed.year == 2010
    assert parsed.quality == "720p"
