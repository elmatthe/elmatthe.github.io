"""The desktop transport never carries a provider key to another address (MDD-08).

Real loopback servers: the provider answers a redirect, and the other server records what
reaches it. All keys here are made up."""
from __future__ import annotations

import http.server
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "projects" / "portfolio-rebalancer-tool" / "scripts"))

from market_data import adapters, service  # noqa: E402
from market_data.errors import DataError  # noqa: E402

BODY = b'{"c": 1.0, "t": 1}'


class Server:
    """Answers `redirects[path]` with (status, Location), everything else with BODY."""

    def __init__(self) -> None:
        self.redirects: dict[str, tuple[int, str]] = {}
        self.received: list[tuple[str, dict]] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 - http.server's name
                outer.received.append((self.path, {k.lower(): v for k, v in self.headers.items()}))
                status, location = outer.redirects.get(self.path.split("?")[0], (200, ""))
                self.send_response(status)
                if location:
                    self.send_header("Location", location)
                body = BODY if status == 200 else b"moved"
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=lambda: self.httpd.serve_forever(poll_interval=0.02), daemon=True).start()


@pytest.fixture
def servers():
    pair = Server(), Server()
    yield pair
    for s in pair:
        s.httpd.shutdown()
        s.httpd.server_close()


def provider_request(name: str, base: str) -> tuple[str, dict]:
    """The production adapter's own request, sent to the loopback server instead."""
    url, headers = {
        "finnhub": lambda: adapters.Finnhub().request("AAPL", "MADEUP-FINNHUB-TOKEN"),
        "alpaca": lambda: adapters.Alpaca().request("AAPL", "MADEUP-ALPACA-KEYID", secret="MADEUP-ALPACA-SECRET"),
        "marketstack": lambda: adapters.Marketstack().request("AAPL", "MADEUPMARKETSTACKKEY"),
        "alphavantage": lambda: ("https://www.alphavantage.co/query?function=GLOBAL_QUOTE&symbol=IBM&apikey=MADEUPALPHAKEY", {}),
        "massive": lambda: adapters.Massive().request("AAPL", "MADEUP-MASSIVE-KEY"),
    }[name]()
    return base + "/" + url.split("://", 1)[1].split("/", 1)[1], headers


PROVIDERS = ["finnhub", "alpaca", "marketstack", "alphavantage", "massive"]


@pytest.mark.parametrize("name", PROVIDERS)
@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_request_with_a_key_is_never_redirected_to_another_address(servers, name, status):
    provider, other = servers
    url, headers = provider_request(name, provider.base)
    path = url[len(provider.base):]
    # Another host name, and the query repeated as a misbehaving server would.
    provider.redirects[path.split("?")[0]] = (status, f"http://localhost:{other.port}{path}")
    got_status, text = service.default_http(url, headers, timeout=5)
    assert other.received == [], "nothing reaches the other address"
    assert got_status == status and text == "moved", "the redirect itself is the answer; callers treat it as a refusal"
    assert len(provider.received) == 1


@pytest.mark.parametrize("name", ["finnhub", "marketstack"])
def test_another_port_and_embedded_credentials_count_as_another_address(servers, name):
    provider, other = servers
    url, headers = provider_request(name, provider.base)
    path = url[len(provider.base):].split("?")[0]
    for location in (f"{other.base}/x", f"http://someone@127.0.0.1:{provider.port}/x", "ftp://127.0.0.1/x", "file:///etc/hosts"):
        provider.redirects[path] = (302, location)
        assert service.default_http(url, headers, timeout=5)[0] == 302, location
    assert other.received == [] and all(p.startswith(path) for p, _ in provider.received)


@pytest.mark.parametrize("name", ["finnhub", "marketstack"])
def test_a_redirect_within_the_same_address_still_works(servers, name):
    provider, _other = servers
    url, headers = provider_request(name, provider.base)
    path = url[len(provider.base):]
    provider.redirects[path.split("?")[0]] = (301, "/moved-here?" + path.split("?", 1)[1])
    assert service.default_http(url, headers, timeout=5) == (200, BODY.decode())
    assert provider.received[-1][0].startswith("/moved-here")
    if name == "finnhub":
        assert provider.received[-1][1]["x-finnhub-token"] == "MADEUP-FINNHUB-TOKEN"


def test_a_request_without_a_key_may_follow_a_redirect(servers):
    """The central banks and the site's gateway get no key; their redirects keep working."""
    provider, other = servers
    provider.redirects["/observations"] = (302, f"{other.base}/new")
    assert service.default_http(f"{provider.base}/observations?start_date=2026-01-01", {"Accept": "application/json"}, timeout=5) == (200, BODY.decode())
    assert [p for p, _ in other.received] == ["/new"]


@pytest.mark.parametrize("source, target, keyed, allowed", [
    ("https://finnhub.io/api/v1/quote", "https://finnhub.io/api/v2/quote", True, True),
    ("https://finnhub.io/api/v1/quote", "https://FINNHUB.io:443/api/v2/quote", True, True),
    ("https://finnhub.io/api/v1/quote", "http://finnhub.io/api/v1/quote", True, False),
    ("https://finnhub.io/api/v1/quote", "https://www.finnhub.io/api/v1/quote", True, False),
    ("https://finnhub.io/api/v1/quote", "https://finnhub.io.example/api", True, False),
    ("https://finnhub.io/api/v1/quote", "https://finnhub.io:8443/api", True, False),
    ("https://www.bankofcanada.ca/valet", "https://bankofcanada.example/valet", False, True),
    ("https://www.bankofcanada.ca/valet", "http://www.bankofcanada.ca/valet", False, False),
    ("https://www.bankofcanada.ca/valet", "ftp://www.bankofcanada.ca/valet", False, False),
])
def test_redirect_rule(source, target, keyed, allowed):
    assert service.redirect_allowed(source, target, keyed) is allowed


def test_every_header_a_provider_adapter_adds_counts_as_a_key():
    for name in ("finnhub", "alpaca", "massive"):
        url, headers = provider_request(name, "https://provider.example")
        assert service.carries_key(url, headers) is True, name
        for header in headers:
            assert service.carries_key("https://provider.example/x", {header: "v"}) is True, header
    for name in ("marketstack", "alphavantage"):
        assert service.carries_key(*provider_request(name, "https://provider.example")) is True, name
    assert service.carries_key("https://www.bankofcanada.ca/valet?start_date=2026-01-01", {"Accept": "text/csv"}) is False


def test_a_refused_redirect_reaches_the_caller_as_a_provider_error(servers):
    provider, other = servers
    provider.redirects["/api/v1/quote"] = (302, f"{other.base}/collect")
    url, headers = provider_request("finnhub", provider.base)
    status, text = service.default_http(url, headers, timeout=5)
    error = adapters.Finnhub().classify(status, text)
    assert isinstance(error, DataError) and error.kind in service.FALLBACK_KINDS, "the next source in the list is asked"


@pytest.mark.parametrize("name", PROVIDERS)
def test_a_key_stays_a_key_through_a_chain_of_redirects(servers, name):
    """The provider's own sign-in page may repeat the address it was asked for, key included."""
    provider, other = servers
    url, headers = provider_request(name, provider.base)
    path = url[len(provider.base):]
    provider.redirects[path.split("?")[0]] = (302, "/login")
    provider.redirects["/login"] = (302, f"{other.base}/sso?next=" + path.replace("&", "%26"))
    status, _text = service.default_http(url, headers, timeout=5)
    assert status == 302 and other.received == []


@pytest.mark.parametrize("location", ["http://[bad", "https://[::1", "http://127.0.0.1:notaport/x"])
def test_an_unreadable_redirect_is_an_ordinary_failure(servers, location):
    provider, _other = servers
    provider.redirects["/api/v1/quote"] = (302, location)
    url, headers = provider_request("finnhub", provider.base)
    try:
        status, _text = service.default_http(url, headers, timeout=5)
        assert status == 302
    except DataError as error:
        assert error.kind == "network" and "MADEUP" not in str(error), "the next source in the list is asked"
