from service import last_order


def test_contract():
    assert last_order([1,2]) == 2
