import pytest

from security.transport import TransportConfigurationError, validate_api_url


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://[::1]:8000",
        "https://api.example.com",
        "https://api.example.com:8443",
        "https://localhost:8000"
    ]
)
def test_valid_transport(url):

    assert validate_api_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        " ",
        "localhost:8000",
        "ftp://example.com",
        "http://example.com",
        "http://192.168.1.10",
        "http://0.0.0.0:8000",
        "http://localhost.example.com",
        "http://127.0.0.1.example.com",
        "http://localhost@evil.example",
        "https://user:pass@example.com",
        "https://example.com/path",
        "https://example.com?key=test",
        "https://example.com#fragment",
        "https://example.com:99999",
        "https://example.com:0",
        "https://example.com:",
        "https://",
        "http://",
        "https://example.com\n",
        "https://example.com ",
        "https://example.com\\test",
        "https://example.com:abc"
    ]
)
def test_invalid_transport(url):

    with pytest.raises(
        TransportConfigurationError
    ):

        validate_api_url(url)


def test_trailing_slash_normalization():

    assert validate_api_url(
        "http://127.0.0.1:8000/"
    ) == "http://127.0.0.1:8000"
