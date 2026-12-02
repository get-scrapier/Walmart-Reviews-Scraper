"""Tests against a mocked API, so nothing here spends a credit."""
from __future__ import annotations

import inspect
import json

import httpx
import pytest
import respx

from scrapier_walmart_reviews import (
    AsyncWalmartReviews,
    AuthenticationError,
    WalmartReviews,
    ConfigurationError,
    InsufficientCreditsError,
    Page,
    RateLimitError,
)

BASE = "https://api.example.test"
URL = f"{BASE}/api/v2/walmart-reviews/"
V1 = f"{BASE}/api/v1/walmart-reviews/"
POLL = f"{BASE}/api/v1/jobs/job-1/"
INPUT = "test-input"
ARGS = (INPUT,)


def client(**kwargs) -> WalmartReviews:
    kwargs.setdefault("max_retries", 0)
    return WalmartReviews("test-key", base_url=BASE, **kwargs)


def ok(data: dict) -> httpx.Response:
    return httpx.Response(200, json={"success": True, "data": data})


def rows(n: int, cursor=None, **envelope) -> httpx.Response:
    body = {"reviews": [{"position": i, "id": f"row{i}"} for i in range(n)]}
    body["next_cursor"] = cursor
    body.update(envelope)
    return ok(body)


# ── configuration ─────────────────────────────────────────────────────────
def test_api_key_is_required(monkeypatch):
    monkeypatch.delenv("SCRAPIER_API_KEY", raising=False)
    with pytest.raises(ConfigurationError, match="API key is required"):
        WalmartReviews()


def test_default_base_url_is_the_customer_gateway():
    from scrapier_walmart_reviews import DEFAULT_BASE_URL

    assert DEFAULT_BASE_URL == "https://proxy.scrapier.io"
    assert WalmartReviews("k").base_url == "https://proxy.scrapier.io"


def test_reserved_parameters_are_rejected():
    with pytest.raises(ConfigurationError, match="reserved"):
        client().fetch({"_proxy_url": "http://evil"})


def test_the_package_names_its_one_endpoint():
    from scrapier_walmart_reviews import ITEMS_KEY, SLUG

    assert SLUG == "walmart-reviews"
    assert ITEMS_KEY == "reviews"


@respx.mock
def test_key_is_sent_as_a_header_only():
    route = respx.post(URL).mock(return_value=rows(1))
    client().reviews_page(*ARGS)
    request = route.calls.last.request
    assert request.headers["x-api-key"] == "test-key"
    assert "test-key" not in str(request.url)
    assert "api_key" not in json.loads(request.content)


# ── the sync and async surfaces must stay in step ─────────────────────────
def test_async_client_mirrors_every_sync_method():
    public = lambda cls: {m for m in dir(cls) if not m.startswith("_")}
    assert public(WalmartReviews) - public(AsyncWalmartReviews) == {"close"}
    assert public(AsyncWalmartReviews) - public(WalmartReviews) == {"aclose"}


def test_every_shared_method_takes_the_same_arguments_in_both_clients():
    public = lambda cls: {m for m in dir(cls) if not m.startswith("_")}
    mismatched = []
    for name in sorted(public(WalmartReviews) & public(AsyncWalmartReviews)):
        sync_attr, async_attr = getattr(WalmartReviews, name), getattr(AsyncWalmartReviews, name)
        if not callable(sync_attr):
            continue
        try:
            a = list(inspect.signature(sync_attr).parameters)
            b = list(inspect.signature(async_attr).parameters)
        except (TypeError, ValueError):  # pragma: no cover - properties
            continue
        if a != b:
            mismatched.append(name)
    assert mismatched == []


def test_the_bulk_form_exists_for_this_endpoint():
    from scrapier_walmart_reviews import BULK_INPUT_KEY

    assert BULK_INPUT_KEY == "urls"
    assert callable(getattr(client(), "bulk"))
    assert callable(getattr(client(), "job"))


# ── the endpoint ──────────────────────────────────────────────────────────
@respx.mock
def test_the_rows_key_is_read_from_the_envelope():
    respx.post(URL).mock(return_value=rows(3))
    page = client().reviews_page(*ARGS)
    assert isinstance(page, Page)
    assert len(page) == 3 and page.items[0]["id"] == "row0"


@respx.mock
def test_the_input_reaches_the_wire_under_its_own_name():
    route = respx.post(URL).mock(return_value=rows(1))
    client().reviews_page(*ARGS)
    assert json.loads(route.calls.last.request.content) == {
        "urls": INPUT,
    }


def test_a_call_without_an_input_raises_before_spending_a_request():
    with pytest.raises(Exception, match="needs"):
        client().reviews_page()


@respx.mock
def test_every_option_reaches_the_wire_under_its_wire_name():
    route = respx.post(URL).mock(return_value=rows(1))
    client().reviews_page(
        INPUT,
        reviews_sort_type="reviews_sort_type-value",
        rating_filter="rating_filter-value",
        max_products=7,
    )
    assert json.loads(route.calls.last.request.content) == {
        "urls": INPUT,
        "reviews_sort_type": "reviews_sort_type-value",
        "rating_filter": "rating_filter-value",
        "max_products": 7,
    }


# ── pagination mechanics ──────────────────────────────────────────────────
@respx.mock
def test_walk_sends_only_the_cursor_and_unlocked_options_on_later_pages():
    route = respx.post(URL).mock(side_effect=[rows(2, "cur-1"), rows(1)])
    client().reviews(*ARGS, use_proxy=True)
    first, second = (json.loads(call.request.content)
                     for call in route.calls)
    assert first["urls"] == INPUT
    # The input and every filter are locked into the cursor.
    assert second == {"cursor": "cur-1", "use_proxy": "true"}


@respx.mock
def test_max_items_truncates_mid_page():
    route = respx.post(URL).mock(return_value=rows(20, "cur-1"))
    assert len(client().reviews(*ARGS, max_items=5)) == 5
    assert route.call_count == 1  # stopped without buying another page


@respx.mock
def test_max_pages_caps_the_number_of_requests():
    route = respx.post(URL).mock(
        side_effect=[rows(2, f"cur-{i}") for i in range(5)]
    )
    assert len(client().reviews(*ARGS, max_pages=3)) == 6
    assert route.call_count == 3


@respx.mock
def test_a_repeated_cursor_does_not_loop_forever():
    route = respx.post(URL).mock(return_value=rows(1, "same"))
    assert len(client().reviews(*ARGS)) == 2
    assert route.call_count == 2


@respx.mock
def test_max_items_of_zero_buys_nothing():
    route = respx.post(URL).mock(return_value=rows(5))
    assert client().reviews(*ARGS, max_items=0) == []
    assert route.call_count == 0


@respx.mock
def test_raw_data_exposes_upstream_payloads_and_no_rows():
    respx.post(URL).mock(
        return_value=ok({"next_cursor": None,
                         "raw_responses": [{"label": "upstream", "status": 200}]})
    )
    page = client().reviews_page(*ARGS, raw_data=True)
    assert len(page) == 0 and page.raw_responses[0]["label"] == "upstream"


@respx.mock
def test_get_mode_sends_a_query_string():
    route = respx.get(URL).mock(return_value=rows(1))
    client().reviews_page(*ARGS, method="GET")
    assert "urls=" in str(route.calls.last.request.url)


# ── errors ────────────────────────────────────────────────────────────────
@respx.mock
def test_401_becomes_authentication_error():
    respx.post(URL).mock(
        return_value=httpx.Response(401, json={"success": False,
                                               "error": "Invalid key."})
    )
    with pytest.raises(AuthenticationError) as caught:
        client().reviews_page(*ARGS)
    assert caught.value.status_code == 401


@respx.mock
def test_429_carries_retry_after():
    respx.post(URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": "12"},
                                    json={"success": False, "error": "slow down"})
    )
    with pytest.raises(RateLimitError) as caught:
        client().reviews_page(*ARGS)
    assert caught.value.retry_after == 12.0


@respx.mock
def test_402_about_the_balance_is_not_retried():
    route = respx.post(URL).mock(
        return_value=httpx.Response(402, json={"error": "Out of credits",
                                               "balance": 0, "required": 1})
    )
    with pytest.raises(InsufficientCreditsError) as caught:
        WalmartReviews("k", base_url=BASE, max_retries=3).reviews_page(*ARGS)
    assert caught.value.balance == 0 and caught.value.required == 1
    assert route.call_count == 1


@respx.mock
def test_a_non_json_5xx_body_still_becomes_a_typed_error():
    # A gateway error page is HTML, not JSON. It must not break parsing.
    respx.post(URL).mock(
        return_value=httpx.Response(
            502, headers={"content-type": "text/html"},
            text="<!DOCTYPE html><html><body>Bad gateway</body></html>",
        )
    )
    from scrapier_walmart_reviews import ServerError

    with pytest.raises(ServerError) as caught:
        client().reviews_page(*ARGS)
    assert caught.value.status_code == 502
    assert "<html>" not in str(caught.value)


@respx.mock
def test_retries_then_succeeds():
    route = respx.post(URL).mock(
        side_effect=[
            httpx.Response(503, headers={"Retry-After": "0"},
                           json={"success": False, "error": "busy"}),
            rows(1),
        ]
    )
    WalmartReviews("k", base_url=BASE, max_retries=2).reviews_page(*ARGS)
    assert route.call_count == 2


@respx.mock
def test_account_and_credits():
    respx.get(f"{BASE}/api/v2/me").mock(
        return_value=httpx.Response(200, json={"plan": "Enterprise",
                                               "credits": {"balance": 1234}})
    )
    assert client().account()["plan"] == "Enterprise"
    assert client().credits() == 1234


# ── v1 bulk jobs ──────────────────────────────────────────────────────────
def accepted() -> httpx.Response:
    return httpx.Response(202, json={
        "success": True,
        "job": {"job_id": "job-1", "status": "queued",
                 "endpoint_slug": "walmart-reviews"},
    })


def polled(status: str, data=None, **extra) -> httpx.Response:
    job = {"job_id": "job-1", "status": status, "errors": []}
    job.update(extra)
    return httpx.Response(200, json={"success": True, "job": job,
                                     "data": data or []})


@respx.mock
def test_bulk_submits_the_inputs_as_an_array():
    route = respx.post(V1).mock(return_value=accepted())
    job = client().bulk([INPUT, INPUT], max_items=500)
    assert json.loads(route.calls.last.request.content) == {
        "urls": [*ARGS, INPUT],
        "max_items": 500,
    }
    assert job.job_id == "job-1" and not job.done


@respx.mock
def test_bulk_accepts_a_single_input():
    route = respx.post(V1).mock(return_value=accepted())
    client().bulk(INPUT)
    assert json.loads(route.calls.last.request.content) == {
        "urls": [*ARGS],
    }


@respx.mock
def test_bulk_idempotency_key_is_sent_as_a_header():
    route = respx.post(V1).mock(return_value=accepted())
    client().bulk(*ARGS, idempotency_key="abc-123")
    assert route.calls.last.request.headers["idempotency-key"] == "abc-123"


@respx.mock
def test_job_wait_polls_until_completed():
    respx.post(V1).mock(return_value=accepted())
    poll = respx.get(POLL).mock(
        side_effect=[polled("processing"), polled("completed", [{"id": 1}])]
    )
    job = client().bulk(INPUT)
    assert job.wait(poll_interval=0.01) == [{"id": 1}]
    assert job.done and poll.call_count == 2


@respx.mock
def test_job_wait_raises_on_a_failed_job():
    from scrapier_walmart_reviews import JobFailedError

    respx.post(V1).mock(return_value=accepted())
    respx.get(POLL).mock(return_value=polled("failed", errors=["blocked"]))
    with pytest.raises(JobFailedError) as caught:
        client().bulk(INPUT).wait(poll_interval=0.01)
    assert caught.value.errors == ["blocked"]


@respx.mock
def test_job_reattaches_by_id():
    respx.get(POLL).mock(return_value=polled("completed", [{"id": 1}]))
    handle = client().job("job-1")
    assert handle.done and handle.data == [{"id": 1}]


# ── async client ──────────────────────────────────────────────────────────
@respx.mock
async def test_async_matches_the_sync_client():
    respx.post(URL).mock(side_effect=[rows(2, "cur-1"), rows(1)])
    async with AsyncWalmartReviews("k", base_url=BASE, max_retries=0) as client_:
        assert len(await client_.reviews(*ARGS)) == 3


@respx.mock
async def test_async_iteration_yields_rows_lazily():
    respx.post(URL).mock(return_value=rows(20, "cur-1"))
    seen = []
    async with AsyncWalmartReviews("k", base_url=BASE, max_retries=0) as client_:
        async for row in client_.iter_reviews(*ARGS, max_items=4):
            seen.append(row)
    assert len(seen) == 4


@respx.mock
async def test_async_bulk_and_job_wait():
    respx.post(V1).mock(return_value=accepted())
    respx.get(POLL).mock(return_value=polled("completed", [{"id": 1}]))
    async with AsyncWalmartReviews("k", base_url=BASE, max_retries=0) as client_:
        job = await client_.bulk(*ARGS)
        assert await job.wait(poll_interval=0.01) == [{"id": 1}]


# ── command line ──────────────────────────────────────────────────────────
@respx.mock
def test_cli_prints_json(capsys, monkeypatch):
    from scrapier_walmart_reviews.cli import EXIT_OK, main

    monkeypatch.setenv("SCRAPIER_API_KEY", "k")
    monkeypatch.setenv("SCRAPIER_BASE_URL", BASE)
    respx.post(URL).mock(return_value=rows(2))

    assert main([*ARGS]) == EXIT_OK
    out = json.loads(capsys.readouterr().out)
    assert len(out) == 2


@respx.mock
def test_cli_jsonl_writes_one_object_per_line(capsys, monkeypatch):
    from scrapier_walmart_reviews.cli import EXIT_OK, main

    monkeypatch.setenv("SCRAPIER_API_KEY", "k")
    monkeypatch.setenv("SCRAPIER_BASE_URL", BASE)
    respx.post(URL).mock(return_value=rows(2))

    assert main([*ARGS, "--jsonl"]) == EXIT_OK
    lines = [l for l in capsys.readouterr().out.splitlines() if l.strip()]
    assert len(lines) == 2 and json.loads(lines[0])["id"] == "row0"


@respx.mock
def test_cli_writes_non_ascii_without_escaping(capsys, monkeypatch):
    from scrapier_walmart_reviews.cli import EXIT_OK, main

    monkeypatch.setenv("SCRAPIER_API_KEY", "k")
    monkeypatch.setenv("SCRAPIER_BASE_URL", BASE)
    respx.post(URL).mock(
        return_value=ok(dict({"reviews": [{"text": "Zürich — 東京 ✨"}]}, next_cursor=None)),
    )
    assert main([*ARGS]) == EXIT_OK
    assert "Zürich" in capsys.readouterr().out


def test_cli_without_a_key_exits_usage(capsys, monkeypatch):
    from scrapier_walmart_reviews.cli import EXIT_USAGE, main

    monkeypatch.delenv("SCRAPIER_API_KEY", raising=False)
    assert main([*ARGS]) == EXIT_USAGE
    assert "api-keys" in capsys.readouterr().err


@respx.mock
def test_cli_reports_an_api_error_as_exit_3(capsys, monkeypatch):
    from scrapier_walmart_reviews.cli import EXIT_API, main

    monkeypatch.setenv("SCRAPIER_API_KEY", "k")
    monkeypatch.setenv("SCRAPIER_BASE_URL", BASE)
    respx.post(URL).mock(
        return_value=httpx.Response(400, json={"success": False,
                                               "error": "bad input"})
    )
    assert main([*ARGS]) == EXIT_API
    assert "bad input" in capsys.readouterr().err

