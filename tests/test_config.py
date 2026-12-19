from config import is_authorized_guild


def test_authorized_guild_integer():

    assert is_authorized_guild(111111)


def test_authorized_guild_string():

    assert is_authorized_guild("222222")


def test_unauthorized_guild():

    assert not is_authorized_guild(999999)


def test_invalid_guild():

    assert not is_authorized_guild("invalid")


def test_missing_guild():

    assert not is_authorized_guild(None)
