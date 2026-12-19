from bitv_poc.config import parse_source_refs


def test_parse_comma_separated_sources() -> None:
    refs = parse_source_refs("@group_one, @channel_one, @channel_two")
    assert refs == ("@group_one", "@channel_one", "@channel_two")


def test_parse_deduplicates_and_keeps_legacy_fields() -> None:
    refs = parse_source_refs("@movies", "@movies", "@series")
    assert refs == ("@movies", "@series")
