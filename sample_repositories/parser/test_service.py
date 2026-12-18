from service import parse_count


def test_contract():
    assert parse_count('bad') == 0
