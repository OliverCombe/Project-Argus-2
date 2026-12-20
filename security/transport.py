from urllib.parse import urlsplit

LOCAL_HOSTS = frozenset({
    "127.0.0.1",
    "localhost",
    "::1"
})


class TransportConfigurationError(RuntimeError):
    pass


def validate_api_url(url):

    if not isinstance(url, str) or not url:

        raise TransportConfigurationError(
            "API URL is missing."
        )

    if (
        not url.isascii()
        or any(ord(char) <= 32 or ord(char) == 127
               for char in url)
        or any(char in url for char in "\\?#%")
    ):

        raise TransportConfigurationError(
            "Invalid API URL."
        )

    try:

        parsed = urlsplit(url)

        hostname = parsed.hostname

        port = parsed.port

    except ValueError as error:

        raise TransportConfigurationError(
            "Malformed API URL."
        ) from error

    if not hostname:

        raise TransportConfigurationError(
            "API hostname is missing."
        )

    if parsed.scheme not in ("http", "https"):

        raise TransportConfigurationError(
            "Unsupported API protocol."
        )

    if (
        parsed.username is not None
        or parsed.password is not None
    ):

        raise TransportConfigurationError(
            "Embedded credentials are prohibited."
        )

    if parsed.path not in ("", "/"):

        raise TransportConfigurationError(
            "API URL must be a base URL."
        )

    if parsed.netloc.endswith(":") or port == 0:

        raise TransportConfigurationError(
            "Invalid API port."
        )

    if (
        parsed.scheme == "http"
        and hostname not in LOCAL_HOSTS
    ):

        raise TransportConfigurationError(
            "Remote API connections require HTTPS."
        )

    return url.rstrip("/")
