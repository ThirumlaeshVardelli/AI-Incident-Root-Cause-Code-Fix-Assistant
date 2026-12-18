from service import display_name


def test_contract():
    assert display_name(None) == ''
