from service import valid_age


def test_contract():
    assert valid_age('19') == False
