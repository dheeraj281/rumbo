"""
Public interface for the Substack API client.

17 typed async functions — one per API Direct endpoint.
This is the ONLY file other modules import from this package.

All calls are GET. Auth via X-API-Key header (APIDIRECT_API_KEY env var).
Quota, retries, caching, and concurrency are handled by _http.py.

Standard: docs/guides/api.md
Endpoint reference: docs/features/01-api-client/DESIGN.md
"""

from __future__ import annotations

from src.core.http_client import _build_params, require_one_of
from src.substack import _http
from src.substack._http import (  # noqa: F401 — re-export exceptions for callers
    AuthError,
    BillingError,
    ConcurrencyError,
    InvalidRequestError,
    QuotaExceededError,
    RumboAPIError,
    UpstreamError,
)
from src.substack._models import (
    CategoryFeedResult,
    CategoryPublicationsResult,
    NoteDetailsResult,
    PostCommentsResult,
    PostDetailsResult,
    PostLikesResult,
    PublicationDetailsResult,
    PublicationPostsResult,
    PublicationRecommendationsResult,
    SearchNotesResult,
    SearchPostsResult,
    SearchPublicationsResult,
    SearchUsersResult,
    TrendingPostsResult,
    UserActivityResult,
    UserPostsResult,
    UserProfileResult,
)


async def trending_posts(*, get_sentiment: bool = False) -> TrendingPostsResult:
    params = _build_params(get_sentiment=True if get_sentiment else None)
    cost = 0.003 + (0.001 if get_sentiment else 0.0)
    raw = await _http.get("/v1/substack/trending", params, cost_usd=cost)
    return TrendingPostsResult.model_validate(raw)


async def search_posts(
    query: str,
    *,
    page: int = 1,
    posted_ago: str | None = None,
    language: str | None = None,
    get_sentiment: bool = False,
) -> SearchPostsResult:
    params = _build_params(
        query=query,
        page=page,
        posted_ago=posted_ago,
        language=language,
        get_sentiment=True if get_sentiment else None,
    )
    cost = 0.003 + (0.001 if get_sentiment else 0.0)
    raw = await _http.get("/v1/substack/posts", params, cost_usd=cost)
    return SearchPostsResult.model_validate(raw)


async def user_profile(
    *,
    username: str | None = None,
    user_id: str | None = None,
    url: str | None = None,
) -> UserProfileResult:
    require_one_of(username=username, user_id=user_id, url=url)
    params = _build_params(username=username, user_id=user_id, url=url)
    raw = await _http.get("/v1/substack/user", params, cost_usd=0.001)
    return UserProfileResult.model_validate(raw)


async def user_posts(
    *,
    username: str | None = None,
    user_id: str | None = None,
    url: str | None = None,
    pages: int = 1,
    get_sentiment: bool = False,
) -> UserPostsResult:
    require_one_of(username=username, user_id=user_id, url=url)
    params = _build_params(
        username=username,
        user_id=user_id,
        url=url,
        pages=pages,
        get_sentiment=True if get_sentiment else None,
    )
    cost = (0.003 + (0.001 if get_sentiment else 0.0)) * pages
    raw = await _http.get("/v1/substack/user/posts", params, cost_usd=cost)
    return UserPostsResult.model_validate(raw)


async def user_activity(
    *,
    username: str | None = None,
    user_id: str | None = None,
    url: str | None = None,
    activity_type: str | None = None,
    pages: int = 1,
) -> UserActivityResult:
    require_one_of(username=username, user_id=user_id, url=url)
    params = _build_params(
        username=username,
        user_id=user_id,
        url=url,
        type=activity_type,
        pages=pages,
    )
    cost = 0.001 * pages
    raw = await _http.get("/v1/substack/user/activity", params, cost_usd=cost)
    return UserActivityResult.model_validate(raw)


def _require_post_id(
    url: str | None,
    post_id: str | None,
    publication: str | None,
    slug: str | None,
) -> None:
    if (publication is None) != (slug is None):
        raise InvalidRequestError("publication and slug must be provided together.")
    has_pub_slug = publication is not None and slug is not None
    count = sum([url is not None, post_id is not None, has_pub_slug])
    if count != 1:
        raise InvalidRequestError(
            "Exactly one of url, post_id, or (publication + slug) is required."
        )


async def post_details(
    *,
    url: str | None = None,
    post_id: str | None = None,
    publication: str | None = None,
    slug: str | None = None,
    get_sentiment: bool = False,
) -> PostDetailsResult:
    _require_post_id(url, post_id, publication, slug)
    params = _build_params(
        url=url,
        post_id=post_id,
        publication=publication,
        slug=slug,
        get_sentiment=True if get_sentiment else None,
    )
    cost = 0.001 + (0.001 if get_sentiment else 0.0)
    raw = await _http.get("/v1/substack/post", params, cost_usd=cost)
    return PostDetailsResult.model_validate(raw)


async def post_comments(
    *,
    url: str | None = None,
    post_id: str | None = None,
    publication: str | None = None,
    slug: str | None = None,
    sort_by: str | None = None,
    get_sentiment: bool = False,
) -> PostCommentsResult:
    _require_post_id(url, post_id, publication, slug)
    params = _build_params(
        url=url,
        post_id=post_id,
        publication=publication,
        slug=slug,
        sort_by=sort_by,
        get_sentiment=True if get_sentiment else None,
    )
    cost = 0.003 + (0.001 if get_sentiment else 0.0)
    raw = await _http.get("/v1/substack/post/comments", params, cost_usd=cost)
    return PostCommentsResult.model_validate(raw)


async def category_publications(
    category: str,
    *,
    tier: str = "all",
    page: int = 1,
) -> CategoryPublicationsResult:
    if category == "bestsellers" and tier != "rising":
        raise InvalidRequestError(
            'The "bestsellers" category only allows tier="rising".'
        )
    params = _build_params(category=category, tier=tier, page=page)
    raw = await _http.get("/v1/substack/category/publications", params, cost_usd=0.003)
    return CategoryPublicationsResult.model_validate(raw)


async def category_feed(
    category: str,
    *,
    sort_by: str | None = None,
    pages: int = 1,
) -> CategoryFeedResult:
    params = _build_params(category=category, sort_by=sort_by, pages=pages)
    cost = 0.001 * pages
    raw = await _http.get("/v1/substack/category/feed", params, cost_usd=cost)
    return CategoryFeedResult.model_validate(raw)


async def search_users(
    query: str,
    *,
    page: int = 1,
) -> SearchUsersResult:
    params = _build_params(query=query, page=page)
    raw = await _http.get("/v1/substack/users", params, cost_usd=0.003)
    return SearchUsersResult.model_validate(raw)


async def search_publications(
    query: str,
    *,
    page: int = 1,
    language: str | None = None,
) -> SearchPublicationsResult:
    params = _build_params(query=query, page=page, language=language)
    raw = await _http.get("/v1/substack/publications", params, cost_usd=0.003)
    return SearchPublicationsResult.model_validate(raw)


async def search_notes(
    query: str,
    *,
    sort_by: str | None = None,
    pages: int = 1,
    get_sentiment: bool = False,
) -> SearchNotesResult:
    params = _build_params(
        query=query,
        sort_by=sort_by,
        pages=pages,
        get_sentiment=True if get_sentiment else None,
    )
    cost = (0.003 + (0.001 if get_sentiment else 0.0)) * pages
    raw = await _http.get("/v1/substack/notes", params, cost_usd=cost)
    return SearchNotesResult.model_validate(raw)


async def publication_details(
    *,
    publication: str | None = None,
    publication_id: str | None = None,
) -> PublicationDetailsResult:
    require_one_of(publication=publication, publication_id=publication_id)
    params = _build_params(publication=publication, publication_id=publication_id)
    raw = await _http.get("/v1/substack/publication", params, cost_usd=0.003)
    return PublicationDetailsResult.model_validate(raw)


async def publication_posts(
    publication: str,
    *,
    query: str | None = None,
    sort_by: str | None = None,
    podcasts_only: bool = False,
    page: int = 1,
    get_sentiment: bool = False,
) -> PublicationPostsResult:
    params = _build_params(
        publication=publication,
        query=query,
        sort_by=sort_by,
        podcasts_only=True if podcasts_only else None,
        page=page,
        get_sentiment=True if get_sentiment else None,
    )
    cost = 0.003 + (0.001 if get_sentiment else 0.0)
    raw = await _http.get("/v1/substack/publication/posts", params, cost_usd=cost)
    return PublicationPostsResult.model_validate(raw)


async def publication_recommendations(
    *,
    publication: str | None = None,
    publication_id: str | None = None,
) -> PublicationRecommendationsResult:
    require_one_of(publication=publication, publication_id=publication_id)
    params = _build_params(publication=publication, publication_id=publication_id)
    raw = await _http.get("/v1/substack/publication/recommendations", params, cost_usd=0.001)
    return PublicationRecommendationsResult.model_validate(raw)


async def post_likes(
    *,
    url: str | None = None,
    post_id: str | None = None,
    publication: str | None = None,
    slug: str | None = None,
) -> PostLikesResult:
    _require_post_id(url, post_id, publication, slug)
    params = _build_params(url=url, post_id=post_id, publication=publication, slug=slug)
    raw = await _http.get("/v1/substack/post/likes", params, cost_usd=0.001)
    return PostLikesResult.model_validate(raw)


async def note_details(
    *,
    url: str | None = None,
    note_id: str | None = None,
    get_sentiment: bool = False,
) -> NoteDetailsResult:
    require_one_of(url=url, note_id=note_id)
    params = _build_params(
        url=url,
        note_id=note_id,
        get_sentiment=True if get_sentiment else None,
    )
    cost = 0.001 + (0.001 if get_sentiment else 0.0)
    raw = await _http.get("/v1/substack/note", params, cost_usd=cost)
    return NoteDetailsResult.model_validate(raw)
