from service import active_users


def test_contract():
    assert active_users(None) == [(2,)]
