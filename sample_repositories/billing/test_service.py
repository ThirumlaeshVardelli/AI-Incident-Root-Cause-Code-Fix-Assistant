from service import tax


def test_contract():
    assert tax(100) == 10
