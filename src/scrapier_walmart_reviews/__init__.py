"""Official Python client for the Scrapier ``walmart-reviews`` endpoint.

Scrape a Walmart product's reviews with photos and verified flags.

Walks a product's reviews, ten a page, with the rating, the text, the
helpful votes, any photos, and whether the purchase was verified.

Also tells you whether a review came from Walmart or was syndicated in
from the manufacturer -- which matters more than it sounds.

::

    from scrapier_walmart_reviews import WalmartReviews

    client = WalmartReviews(api_key="sk_live_...")   # or $SCRAPIER_API_KEY

    url = "https://www.walmart.com/ip/Apple-AirPods-4/11381374703"
    print(client.total_reviews(url), client.total_pages(url))

    for review in client.iter_reviews(url, max_items=100):
        if review["syndication_source"]:
            continue          # not a Walmart customer
        if review["verified_purchase"]:
            print(review["rating"], review["text"][:70])

For many inputs at once there is ``client.bulk(...)``, which submits a
background job instead of paging.

:class:`AsyncWalmartReviews` is the same surface, awaited.

One package per endpoint: this one wraps ``walmart-reviews`` and nothing
else. See the README for the other Scrapier endpoint packages.

Create a key at https://app.scrapier.io/dashboard/api-keys.
"""
from ._endpoints import ENDPOINT, ITEMS_KEY, SLUG, BULK_INPUT_KEY
from ._http import DEFAULT_BASE_URL, ENV_API_KEY, ENV_BASE_URL
from ._version import __version__
from .async_client import AsyncWalmartReviews
from .client import WalmartReviews
from .errors import (
    APIError,
    AuthenticationError,
    BadRequestError,
    ConfigurationError,
    InsufficientCreditsError,
    JobFailedError,
    NotFoundError,
    RateLimitError,
    ScrapeTimeoutError,
    ScrapierError,
    ServerError,
    ServiceUnavailableError,
    TransportError,
)
from .jobs import AsyncJob, Job
from .models import Page

__all__ = [
    "__version__",
    "WalmartReviews",
    "AsyncWalmartReviews",
    "Page",
    "Job",
    "AsyncJob",
    "ScrapierError",
    "ConfigurationError",
    "TransportError",
    "APIError",
    "BadRequestError",
    "AuthenticationError",
    "InsufficientCreditsError",
    "NotFoundError",
    "RateLimitError",
    "ServiceUnavailableError",
    "ScrapeTimeoutError",
    "ServerError",
    "JobFailedError",
    "DEFAULT_BASE_URL",
    "ENV_API_KEY",
    "ENV_BASE_URL",
    "ENDPOINT",
    "SLUG",
    "ITEMS_KEY",
    "BULK_INPUT_KEY",
]
