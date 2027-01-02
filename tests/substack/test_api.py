"""Tests for src/substack/api.py — trending_posts, search_posts, user endpoints."""
from __future__ import annotations

import pytest
import respx

from src.core import storage
from src.substack import api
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
from src.substack.api import InvalidRequestError, QuotaExceededError

_TRENDING_URL = "https://apidirect.io/v1/substack/trending"
_SEARCH_POSTS_URL = "https://apidirect.io/v1/substack/posts"

_TRENDING_FIXTURE = {
    "count": 2,
    "posts": [
        {
            "post_id": "111",
            "title": "AI is changing everything",
            "url": "https://example.substack.com/p/ai",
            "author_name": "Alice",
            "author_id": "999",
            "likes": 250,
            "type": "newsletter",
            "lang": "en",
        },
        {
            "post_id": "222",
            "title": "The future of LLMs",
            "url": "https://another.substack.com/p/llms",
            "author_name": "Bob",
            "author_id": "888",
            "likes": 180,
            "type": "newsletter",
            "lang": "en",
        },
    ],
}

_SEARCH_POSTS_FIXTURE = {
    "query": "AI",
    "page": 1,
    "has_next_page": True,
    "count": 1,
    "posts": [
        {
            "post_id": "333",
            "title": "Understanding AI safety",
            "url": "https://safety.substack.com/p/ai-safety",
            "author_name": "Carol",
            "author_id": "777",
            "likes": 300,
            "type": "newsletter",
            "lang": "en",
        }
    ],
    "publications": [],
}


@pytest.fixture(autouse=True)
def setup_env(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APIDIRECT_API_KEY", "test-key-not-real")
    monkeypatch.setenv("RUMBO_DB_PATH", str(tmp_path / "test.db"))  # type: ignore[arg-type]
    monkeypatch.setenv("RUMBO_CACHE_TTL_HOURS", "6")
    storage.init_db()


# ── trending_posts ─────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_trending_posts_returns_typed_result() -> None:
    with respx.mock:
        respx.get(_TRENDING_URL).respond(200, json=_TRENDING_FIXTURE)
        result = await api.trending_posts()

    assert isinstance(result, TrendingPostsResult)
    assert len(result.posts) == 2
    assert result.count == 2


@pytest.mark.anyio
async def test_trending_posts_post_fields() -> None:
    with respx.mock:
        respx.get(_TRENDING_URL).respond(200, json=_TRENDING_FIXTURE)
        result = await api.trending_posts()

    post = result.posts[0]
    assert post.post_id == "111"
    assert post.title == "AI is changing everything"
    assert post.author_name == "Alice"
    assert post.likes == 250


@pytest.mark.anyio
async def test_trending_posts_quota_exceeded() -> None:
    # Exhaust quota before the call
    for _ in range(50):
        storage.track_usage("/v1/substack/trending", 0.003)

    with respx.mock:
        respx.get(_TRENDING_URL).respond(200, json=_TRENDING_FIXTURE)
        with pytest.raises(QuotaExceededError):
            await api.trending_posts()


@pytest.mark.anyio
async def test_trending_posts_omits_sentiment_param_by_default() -> None:
    captured: list[str] = []

    def handler(request: respx.patterns.M) -> respx.MockResponse:  # type: ignore[name-defined]
        captured.append(str(request.url))
        return respx.MockResponse(200, json=_TRENDING_FIXTURE)

    with respx.mock:
        respx.get(_TRENDING_URL).mock(side_effect=handler)
        await api.trending_posts()

    assert "get_sentiment" not in captured[0]


# ── search_posts ───────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_search_posts_returns_typed_result() -> None:
    with respx.mock:
        respx.get(_SEARCH_POSTS_URL).respond(200, json=_SEARCH_POSTS_FIXTURE)
        result = await api.search_posts("AI")

    assert isinstance(result, SearchPostsResult)
    assert len(result.posts) == 1
    assert result.query == "AI"
    assert result.has_next_page is True


@pytest.mark.anyio
async def test_search_posts_post_fields() -> None:
    with respx.mock:
        respx.get(_SEARCH_POSTS_URL).respond(200, json=_SEARCH_POSTS_FIXTURE)
        result = await api.search_posts("AI")

    post = result.posts[0]
    assert post.post_id == "333"
    assert post.title == "Understanding AI safety"
    assert post.author_name == "Carol"


@pytest.mark.anyio
async def test_search_posts_quota_exceeded() -> None:
    for _ in range(50):
        storage.track_usage("/v1/substack/posts", 0.003)

    with respx.mock:
        respx.get(_SEARCH_POSTS_URL).respond(200, json=_SEARCH_POSTS_FIXTURE)
        with pytest.raises(QuotaExceededError):
            await api.search_posts("AI")


# ── user endpoints ─────────────────────────────────────────────────────────────

_USER_PROFILE_URL = "https://apidirect.io/v1/substack/user"
_USER_POSTS_URL = "https://apidirect.io/v1/substack/user/posts"
_USER_ACTIVITY_URL = "https://apidirect.io/v1/substack/user/activity"

_USER_PROFILE_FIXTURE = {
    "user": {
        "user_id": "42",
        "username": "alice",
        "full_name": "Alice Example",
        "biography": "Writing about AI.",
        "profile_pic_url": "https://example.com/pic.jpg",
        "url": "https://substack.com/@alice",
        "follower_count": 1200,
        "subscriber_count": 800,
        "bestseller_tier": 1000,
        "is_bestseller": True,
        "twitter_handle": "alice_writes",
    }
}

_USER_POSTS_FIXTURE = {
    "username": "alice",
    "user_id": "42",
    "count": 1,
    "pages": 1,
    "posts": [
        {
            "post_id": "555",
            "title": "My AI journey",
            "url": "https://alice.substack.com/p/ai-journey",
            "author_name": "Alice Example",
            "author_id": "42",
            "likes": 90,
            "type": "newsletter",
        }
    ],
}

_USER_ACTIVITY_FIXTURE = {
    "username": "alice",
    "user_id": "42",
    "count": 1,
    "pages": 1,
    "items": [
        {
            "note_id": "n-999",
            "type": "note",
            "body": "Excited about the new model release!",
            "date": "2026-12-01T12:00:00Z",
            "author_name": "Alice Example",
            "author_id": "42",
            "likes": 15,
            "url": "https://substack.com/p/c-n-999",
        }
    ],
}


@pytest.mark.anyio
async def test_user_profile_happy_path() -> None:
    with respx.mock:
        respx.get(_USER_PROFILE_URL).respond(200, json=_USER_PROFILE_FIXTURE)
        result = await api.user_profile(username="alice")

    assert isinstance(result, UserProfileResult)
    assert result.user is not None
    assert result.user.user_id == "42"
    assert result.user.username == "alice"
    assert result.user.is_bestseller is True


@pytest.mark.anyio
async def test_user_profile_two_identifiers_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.user_profile(username="alice", user_id="42")


@pytest.mark.anyio
async def test_user_profile_no_identifier_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.user_profile()


@pytest.mark.anyio
async def test_user_posts_happy_path() -> None:
    with respx.mock:
        respx.get(_USER_POSTS_URL).respond(200, json=_USER_POSTS_FIXTURE)
        result = await api.user_posts(username="alice")

    assert isinstance(result, UserPostsResult)
    assert len(result.posts) == 1
    assert result.posts[0].post_id == "555"
    assert result.username == "alice"


@pytest.mark.anyio
async def test_user_posts_two_identifiers_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.user_posts(username="alice", url="https://substack.com/@alice")


@pytest.mark.anyio
async def test_user_activity_happy_path() -> None:
    with respx.mock:
        respx.get(_USER_ACTIVITY_URL).respond(200, json=_USER_ACTIVITY_FIXTURE)
        result = await api.user_activity(username="alice")

    assert isinstance(result, UserActivityResult)
    assert len(result.items) == 1
    assert result.items[0].note_id == "n-999"
    assert result.items[0].type == "note"


@pytest.mark.anyio
async def test_user_activity_two_identifiers_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.user_activity(user_id="42", url="https://substack.com/@alice")


# ── post endpoints ─────────────────────────────────────────────────────────────

_POST_DETAILS_URL = "https://apidirect.io/v1/substack/post"
_POST_COMMENTS_URL = "https://apidirect.io/v1/substack/post/comments"

_POST_DETAILS_FIXTURE = {
    "post": {
        "post_id": "777",
        "title": "Understanding transformers",
        "subtitle": "A deep dive",
        "url": "https://ml.substack.com/p/transformers",
        "slug": "transformers",
        "author_name": "Dave",
        "author_id": "10",
        "likes": 500,
        "type": "newsletter",
        "is_paid": False,
        "body_html": "<p>Content here</p>",
        "body_text": "Content here",
        "body_is_preview": False,
        "wordcount": 1200,
        "publication_id": 777,
        "podcast_duration": 0,
        "video_duration": 0,
    }
}

_POST_COMMENTS_FIXTURE = {
    "post_id": "777",
    "post_url": "https://ml.substack.com/p/transformers",
    "sort_by": "relevance",
    "total": 78,
    "count": 79,  # count can exceed total
    "truncated": False,
    "comments": [
        {
            "comment_id": "c-1",
            "body": "Great post!",
            "author_name": "Eve",
            "author_id": "20",
            "likes": 5,
            "children": [
                {
                    "comment_id": "c-2",
                    "body": "Agreed!",
                    "author_name": "Frank",
                    "author_id": "21",
                    "likes": 2,
                    "children": [],
                }
            ],
        }
    ],
}


@pytest.mark.anyio
async def test_post_details_by_url() -> None:
    with respx.mock:
        respx.get(_POST_DETAILS_URL).respond(200, json=_POST_DETAILS_FIXTURE)
        result = await api.post_details(url="https://ml.substack.com/p/transformers")

    assert isinstance(result, PostDetailsResult)
    assert result.post is not None
    assert result.post.post_id == "777"
    assert result.post.body_is_preview is False


@pytest.mark.anyio
async def test_post_details_by_publication_and_slug() -> None:
    with respx.mock:
        respx.get(_POST_DETAILS_URL).respond(200, json=_POST_DETAILS_FIXTURE)
        result = await api.post_details(publication="ml", slug="transformers")

    assert result.post is not None
    assert result.post.title == "Understanding transformers"


@pytest.mark.anyio
async def test_post_details_two_identifiers_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.post_details(url="https://ml.substack.com/p/transformers", post_id="777")


@pytest.mark.anyio
async def test_post_details_publication_without_slug_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.post_details(publication="ml")


@pytest.mark.anyio
async def test_post_comments_nested_children() -> None:
    with respx.mock:
        respx.get(_POST_COMMENTS_URL).respond(200, json=_POST_COMMENTS_FIXTURE)
        result = await api.post_comments(url="https://ml.substack.com/p/transformers")

    assert isinstance(result, PostCommentsResult)
    assert len(result.comments) == 1
    assert result.comments[0].comment_id == "c-1"
    child = result.comments[0].children[0]
    assert child.comment_id == "c-2"
    assert child.body == "Agreed!"


@pytest.mark.anyio
async def test_post_comments_count_can_exceed_total() -> None:
    with respx.mock:
        respx.get(_POST_COMMENTS_URL).respond(200, json=_POST_COMMENTS_FIXTURE)
        result = await api.post_comments(post_id="777")

    assert result.count == 79
    assert result.total == 78
    assert result.count > result.total  # type: ignore[operator]


@pytest.mark.anyio
async def test_post_comments_two_identifiers_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.post_comments(post_id="777", url="https://ml.substack.com/p/transformers")


# ── category endpoints ─────────────────────────────────────────────────────────

_CATEGORY_PUBLICATIONS_URL = "https://apidirect.io/v1/substack/category/publications"
_CATEGORY_FEED_URL = "https://apidirect.io/v1/substack/category/feed"

_CATEGORY_PUBLICATIONS_FIXTURE = {
    "category": "technology",
    "tier": "all",
    "page": 1,
    "has_next_page": True,
    "count": 2,
    "publications": [
        {
            "id": "pub-1",
            "name": "AI Weekly",
            "subdomain": "aiweekly",
            "rank": 1,
            "subscriber_count": 50000,
            "is_bestseller": True,
        },
        {
            "id": "pub-2",
            "name": "Tech Digest",
            "subdomain": "techdigest",
            "rank": 2,
            "subscriber_count": 30000,
            "is_bestseller": False,
        },
    ],
}

_CATEGORY_FEED_FIXTURE = {
    "category": {"category_id": 4, "name": "Technology"},
    "sort_by": "top",
    "pages": 1,
    "count": 2,
    "items": [
        {
            "type": "note",
            "note_id": "n-100",
            "body": "Big AI news today!",
            "author_name": "Grace",
            "author_id": "30",
            "likes": 42,
            "lang": "en",
        },
        {
            "type": "post",
            "note_id": "n-101",
            "body": "New model released.",
            "author_name": "Henry",
            "author_id": "31",
            "likes": 18,
            "lang": "en",
        },
    ],
}


@pytest.mark.anyio
async def test_category_publications_returns_typed_result() -> None:
    with respx.mock:
        respx.get(_CATEGORY_PUBLICATIONS_URL).respond(200, json=_CATEGORY_PUBLICATIONS_FIXTURE)
        result = await api.category_publications("technology")

    assert isinstance(result, CategoryPublicationsResult)
    assert len(result.publications) == 2
    assert result.category == "technology"
    assert result.tier == "all"
    assert result.publications[0].rank == 1
    assert result.publications[0].name == "AI Weekly"


@pytest.mark.anyio
async def test_category_publications_bestsellers_tier_all_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.category_publications("bestsellers")


@pytest.mark.anyio
async def test_category_publications_bestsellers_tier_rising_ok() -> None:
    fixture = {**_CATEGORY_PUBLICATIONS_FIXTURE, "category": "bestsellers", "tier": "rising"}
    with respx.mock:
        respx.get(_CATEGORY_PUBLICATIONS_URL).respond(200, json=fixture)
        result = await api.category_publications("bestsellers", tier="rising")

    assert result.category == "bestsellers"
    assert result.tier == "rising"


@pytest.mark.anyio
async def test_category_feed_returns_typed_result() -> None:
    with respx.mock:
        respx.get(_CATEGORY_FEED_URL).respond(200, json=_CATEGORY_FEED_FIXTURE)
        result = await api.category_feed("technology")

    assert isinstance(result, CategoryFeedResult)
    assert result.category is not None
    assert result.category.name == "Technology"
    assert result.count == 2
    assert len(result.items) == 2


@pytest.mark.anyio
async def test_category_feed_item_fields() -> None:
    with respx.mock:
        respx.get(_CATEGORY_FEED_URL).respond(200, json=_CATEGORY_FEED_FIXTURE)
        result = await api.category_feed("technology")

    item = result.items[0]
    assert item.type == "note"
    assert item.note_id == "n-100"
    assert item.author_name == "Grace"
    assert item.likes == 42


# ── search_users / search_publications / search_notes ─────────────────────────

_SEARCH_USERS_URL = "https://apidirect.io/v1/substack/users"
_SEARCH_PUBLICATIONS_URL = "https://apidirect.io/v1/substack/publications"
_SEARCH_NOTES_URL = "https://apidirect.io/v1/substack/notes"

_SEARCH_USERS_FIXTURE = {
    "query": "alice",
    "page": 1,
    "has_next_page": False,
    "count": 1,
    "users": [
        {
            "user_id": "42",
            "username": "alice",
            "full_name": "Alice Example",
            "biography": "Writing about AI.",
            "profile_pic_url": "https://example.com/pic.jpg",
            "url": "https://substack.com/@alice",
            "follower_count": 1200,
            "subscriber_count": 800,
            "bestseller_tier": 1000,
            "is_bestseller": True,
            "paid_subscriber_band": "1k-5k",
            "paid_subscriber_floor": 1000,
            "primary_publication": {
                "publication_id": 99,
                "name": "Alice's Newsletter",
                "subdomain": "alice",
                "url": "https://alice.substack.com",
                "logo_url": "https://example.com/logo.png",
            },
        }
    ],
}

_SEARCH_PUBLICATIONS_FIXTURE = {
    "query": "ai newsletter",
    "page": 1,
    "has_next_page": True,
    "count": 2,
    "publications": [
        {
            "publication_id": 1,
            "name": "AI Weekly",
            "subdomain": "aiweekly",
            "url": "https://aiweekly.substack.com",
            "type": "newsletter",
            "language": "en",
            "description": "Weekly AI news.",
            "subscriber_count": 50000,
            "is_bestseller": True,
            "bestseller_tier": 10000,
        },
        {
            "publication_id": 2,
            "name": "Deep Learning Daily",
            "subdomain": "dld",
            "url": "https://dld.substack.com",
            "type": "newsletter",
            "language": "en",
            "subscriber_count": 12000,
            "is_bestseller": False,
            "bestseller_tier": 1000,
        },
    ],
}

_SEARCH_NOTES_FIXTURE = {
    "query": "LLM agents",
    "sort_by": "most_recent",
    "pages": 1,
    "count": 2,
    "notes": [
        {
            "note_id": "n-200",
            "body": "LLM agents are transforming workflows.",
            "author_name": "Ivan",
            "author_id": "50",
            "likes": 30,
            "lang": "en",
            "url": "https://substack.com/p/c-n-200",
        },
        {
            "note_id": "n-201",
            "body": "ReAct pattern still rules.",
            "author_name": "Judy",
            "author_id": "51",
            "likes": 15,
            "lang": "en",
        },
    ],
}


@pytest.mark.anyio
async def test_search_users_returns_typed_result() -> None:
    with respx.mock:
        respx.get(_SEARCH_USERS_URL).respond(200, json=_SEARCH_USERS_FIXTURE)
        result = await api.search_users("alice")

    assert isinstance(result, SearchUsersResult)
    assert result.query == "alice"
    assert len(result.users) == 1
    assert result.users[0].user_id == "42"
    assert result.users[0].is_bestseller is True


@pytest.mark.anyio
async def test_search_users_primary_publication() -> None:
    with respx.mock:
        respx.get(_SEARCH_USERS_URL).respond(200, json=_SEARCH_USERS_FIXTURE)
        result = await api.search_users("alice")

    pub = result.users[0].primary_publication
    assert pub is not None
    assert pub.publication_id == "99"
    assert pub.name == "Alice's Newsletter"


@pytest.mark.anyio
async def test_search_publications_returns_typed_result() -> None:
    with respx.mock:
        respx.get(_SEARCH_PUBLICATIONS_URL).respond(200, json=_SEARCH_PUBLICATIONS_FIXTURE)
        result = await api.search_publications("ai newsletter")

    assert isinstance(result, SearchPublicationsResult)
    assert result.query == "ai newsletter"
    assert result.has_next_page is True
    assert len(result.publications) == 2
    assert result.publications[0].publication_id == "1"
    assert result.publications[0].subscriber_count == 50000


@pytest.mark.anyio
async def test_search_notes_returns_typed_result() -> None:
    with respx.mock:
        respx.get(_SEARCH_NOTES_URL).respond(200, json=_SEARCH_NOTES_FIXTURE)
        result = await api.search_notes("LLM agents")

    assert isinstance(result, SearchNotesResult)
    assert result.query == "LLM agents"
    assert result.count == 2
    assert len(result.notes) == 2
    assert result.notes[0].note_id == "n-200"


@pytest.mark.anyio
async def test_search_notes_omits_sentiment_by_default() -> None:
    captured: list[str] = []

    def handler(request: respx.patterns.M) -> respx.MockResponse:  # type: ignore[name-defined]
        captured.append(str(request.url))
        return respx.MockResponse(200, json=_SEARCH_NOTES_FIXTURE)

    with respx.mock:
        respx.get(_SEARCH_NOTES_URL).mock(side_effect=handler)
        await api.search_notes("LLM agents")

    assert "get_sentiment" not in captured[0]


# ── publication endpoints ──────────────────────────────────────────────────────

_PUB_DETAILS_URL = "https://apidirect.io/v1/substack/publication"
_PUB_POSTS_URL = "https://apidirect.io/v1/substack/publication/posts"
_PUB_RECS_URL = "https://apidirect.io/v1/substack/publication/recommendations"

_PUB_DETAILS_FIXTURE = {
    "publication": {
        "publication_id": 10,
        "name": "AI Insider",
        "subdomain": "aiinsider",
        "url": "https://aiinsider.substack.com",
        "type": "newsletter",
        "language": "en",
        "description": "Deep dives into AI.",
        "subscriber_count": 25000,
        "is_bestseller": True,
        "bestseller_tier": 10000,
        "contributors": [
            {
                "user_id": "60",
                "username": "karen",
                "full_name": "Karen Lee",
                "bestseller_tier": 1000,
                "is_byline_only": False,
                "url": "https://substack.com/@karen",
            }
        ],
    }
}

_PUB_POSTS_FIXTURE = {
    "publication": "aiinsider",
    "publication_url": "https://aiinsider.substack.com",
    "sort_by": "most_recent",
    "query": None,
    "podcasts_only": False,
    "page": 1,
    "has_next_page": True,
    "count": 1,
    "posts": [
        {
            "post_id": "900",
            "title": "GPT-5 breakdown",
            "url": "https://aiinsider.substack.com/p/gpt5",
            "author_name": "Karen Lee",
            "author_id": "60",
            "likes": 320,
            "type": "newsletter",
            "publication_id": 10,
            "podcast_duration": 0,
            "video_duration": 0,
        }
    ],
}

_PUB_RECS_FIXTURE = {
    "publication": {
        "publication_id": 10,
        "name": "AI Insider",
        "subdomain": "aiinsider",
        "url": "https://aiinsider.substack.com",
        "logo_url": "https://aiinsider.substack.com/logo.png",
    },
    "recommends_count": 2,
    "recommended_by_count": 1,
    "recommends": [
        {
            "publication_id": 20,
            "name": "ML Digest",
            "subdomain": "mldigest",
            "url": "https://mldigest.substack.com",
            "blurb": "Great ML content.",
            "date": "2026-11-01",
        }
    ],
    "recommended_by": [
        {
            "publication_id": 30,
            "name": "Data Science Now",
            "subdomain": "dsnow",
            "url": "https://dsnow.substack.com",
            "blurb": "",
            "date": "2026-10-15",
        }
    ],
}


@pytest.mark.anyio
async def test_publication_details_happy_path() -> None:
    with respx.mock:
        respx.get(_PUB_DETAILS_URL).respond(200, json=_PUB_DETAILS_FIXTURE)
        result = await api.publication_details(publication="aiinsider")

    assert isinstance(result, PublicationDetailsResult)
    assert result.publication is not None
    assert result.publication.publication_id == "10"
    assert result.publication.name == "AI Insider"
    assert len(result.publication.contributors) == 1
    assert result.publication.contributors[0].username == "karen"


@pytest.mark.anyio
async def test_publication_details_no_identifier_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.publication_details()


@pytest.mark.anyio
async def test_publication_details_two_identifiers_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.publication_details(publication="aiinsider", publication_id="pub-10")


@pytest.mark.anyio
async def test_publication_posts_happy_path() -> None:
    with respx.mock:
        respx.get(_PUB_POSTS_URL).respond(200, json=_PUB_POSTS_FIXTURE)
        result = await api.publication_posts("aiinsider")

    assert isinstance(result, PublicationPostsResult)
    assert result.publication == "aiinsider"
    assert result.has_next_page is True
    assert len(result.posts) == 1
    assert result.posts[0].post_id == "900"


@pytest.mark.anyio
async def test_publication_recommendations_happy_path() -> None:
    with respx.mock:
        respx.get(_PUB_RECS_URL).respond(200, json=_PUB_RECS_FIXTURE)
        result = await api.publication_recommendations(publication="aiinsider")

    assert isinstance(result, PublicationRecommendationsResult)
    assert result.publication is not None
    assert result.publication.publication_id == "10"
    assert result.recommends_count == 2
    assert len(result.recommends) == 1
    assert result.recommends[0].publication_id == "20"
    assert len(result.recommended_by) == 1


@pytest.mark.anyio
async def test_publication_recommendations_two_identifiers_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.publication_recommendations(publication="aiinsider", publication_id="pub-10")


# ── post_likes / note_details ──────────────────────────────────────────────────

_POST_LIKES_URL = "https://apidirect.io/v1/substack/post/likes"
_NOTE_DETAILS_URL = "https://apidirect.io/v1/substack/note"

_POST_LIKES_FIXTURE = {
    "post_id": "777",
    "post_url": "https://ml.substack.com/p/transformers",
    "total": 3,
    "count": 2,
    "likes": [
        {
            "user_id": "70",
            "full_name": "Leo Marks",
            "profile_pic_url": "https://example.com/leo.jpg",
            "bestseller_tier": 1000,
            "is_bestseller": True,
            "primary_publication": {
                "publication_id": 70,
                "name": "Leo's Letter",
                "subdomain": "leo",
                "url": "https://leo.substack.com",
            },
            "url": "https://substack.com/@leo",
        },
        {
            "user_id": "71",
            "full_name": "Mia Chen",
            "bestseller_tier": 0,
            "is_bestseller": False,
            "primary_publication": None,
            "url": "https://substack.com/@mia",
        },
    ],
}

_NOTE_DETAILS_FIXTURE = {
    "count": 1,
    "note": {
        "note_id": "n-500",
        "body": "This is a fascinating thread.",
        "author_name": "Nina",
        "author_id": "80",
        "likes": 25,
        "lang": "en",
        "url": "https://substack.com/p/c-n-500",
    },
    "replies": [
        {
            "note_id": "n-501",
            "body": "Agreed, really insightful.",
            "author_name": "Oscar",
            "author_id": "81",
            "likes": 3,
            "replies_list": [
                {
                    "note_id": "n-502",
                    "body": "Thanks!",
                    "author_name": "Nina",
                    "author_id": "80",
                    "likes": 1,
                    "replies_list": [],
                }
            ],
        }
    ],
}


@pytest.mark.anyio
async def test_post_likes_happy_path() -> None:
    with respx.mock:
        respx.get(_POST_LIKES_URL).respond(200, json=_POST_LIKES_FIXTURE)
        result = await api.post_likes(post_id="777")

    assert isinstance(result, PostLikesResult)
    assert result.post_id == "777"
    assert result.total == 3
    assert len(result.likes) == 2
    assert result.likes[0].user_id == "70"
    assert result.likes[0].is_bestseller is True
    assert result.likes[0].primary_publication is not None
    assert result.likes[0].primary_publication.publication_id == "70"


@pytest.mark.anyio
async def test_post_likes_no_identifier_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.post_likes()


@pytest.mark.anyio
async def test_note_details_happy_path() -> None:
    with respx.mock:
        respx.get(_NOTE_DETAILS_URL).respond(200, json=_NOTE_DETAILS_FIXTURE)
        result = await api.note_details(note_id="n-500")

    assert isinstance(result, NoteDetailsResult)
    assert result.note is not None
    assert result.note.note_id == "n-500"
    assert result.note.author_name == "Nina"
    assert result.count == 1


@pytest.mark.anyio
async def test_note_details_nested_replies() -> None:
    with respx.mock:
        respx.get(_NOTE_DETAILS_URL).respond(200, json=_NOTE_DETAILS_FIXTURE)
        result = await api.note_details(url="https://substack.com/p/c-n-500")

    assert len(result.replies) == 1
    reply = result.replies[0]
    assert reply.note_id == "n-501"
    assert len(reply.replies_list) == 1
    assert reply.replies_list[0].note_id == "n-502"


@pytest.mark.anyio
async def test_note_details_no_identifier_raises() -> None:
    with pytest.raises(InvalidRequestError):
        await api.note_details()
