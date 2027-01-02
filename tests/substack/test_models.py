"""Model audit tests — every documented API field must be present in its Pydantic model.

Fixtures contain every field listed in api_direct_main_task.md for each model.
Tests confirm fields are accessible (not silently dropped by extra="ignore").
"""
from __future__ import annotations

from src.substack._models import (
    ActivityItem,
    CategoryFeedItem,
    CategoryFeedResult,
    PostComment,
    SearchPublication,
    SubstackNote,
    SubstackPost,
    SubstackUser,
)

# ── SubstackPost ───────────────────────────────────────────────────────────────

_POST_FIXTURE: dict = {
    "post_id": "111",
    "title": "AI is changing everything",
    "subtitle": "A deep dive",
    "url": "https://example.substack.com/p/ai",
    "slug": "ai",
    "snippet": "Short preview...",
    "tags": ["AI", "LLM"],
    "type": "newsletter",
    "lang": "en",
    "date": "2026-12-25T10:00:00Z",
    "author": "alice",
    "author_name": "Alice Smith",
    "author_id": "999",
    "author_url": "https://substack.com/@alice",
    "authors": [{"name": "Alice Smith", "handle": "alice"}],
    "likes": 250,
    "comments": 42,
    "restacks": 10,
    "replies": 5,
    "reactions": {"❤️": 12},
    "is_paid": False,
    "audience": "everyone",
    "wordcount": 1500,
    "cover_image_url": "https://example.com/cover.jpg",
    "audio_url": "https://example.com/audio.mp3",
    "podcast_url": "https://example.com/podcast",
    "podcast_duration": 1800,
    "podcast_image_url": "https://example.com/podcast.jpg",
    "video_duration": 600,
    "publication": "example",
    "publication_id": 743591,
    "publication_url": "https://example.substack.com",
    "unknown_future_field": "should be ignored",
}


def test_substack_post_all_documented_fields() -> None:
    post = SubstackPost.model_validate(_POST_FIXTURE)
    assert post.post_id == "111"
    assert post.tags == ["AI", "LLM"]
    assert post.authors == [{"name": "Alice Smith", "handle": "alice"}]
    assert post.reactions == {"❤️": 12}
    assert post.audio_url == "https://example.com/audio.mp3"
    assert post.podcast_url == "https://example.com/podcast"
    assert post.podcast_duration == "1800"
    assert post.podcast_image_url == "https://example.com/podcast.jpg"
    assert post.video_duration == "600"
    assert post.publication == "example"


def test_substack_post_coerces_int_fields_to_str() -> None:
    """Real API returns publication_id, podcast_duration, video_duration as integers."""
    post = SubstackPost.model_validate(_POST_FIXTURE)
    assert post.publication_id == "743591"
    assert post.podcast_duration == "1800"
    assert post.video_duration == "600"


def test_substack_post_ignores_unknown_fields() -> None:
    post = SubstackPost.model_validate(_POST_FIXTURE)
    assert not hasattr(post, "unknown_future_field")


# ── SubstackNote ───────────────────────────────────────────────────────────────

_NOTE_FIXTURE: dict = {
    "note_id": "n_123",
    "body": "This is a note about AI.",
    "date": "2026-12-25T10:00:00Z",
    "author": "alice",
    "author_name": "Alice Smith",
    "author_id": "999",
    "author_url": "https://substack.com/@alice",
    "author_pic_url": "https://example.com/pic.jpg",
    "author_bestseller_tier": 1000,
    "source": "substack.com",
    "domain": "example.substack.com",
    "likes": 50,
    "replies": 5,
    "restacks": 3,
    "reactions": {"❤️": 8},
    "lang": "en",
    "attachments": [{"type": "image", "url": "https://example.com/img.jpg"}],
    "publication": "example",
    "url": "https://substack.com/p/note/n_123",
}


def test_substack_note_all_documented_fields() -> None:
    note = SubstackNote.model_validate(_NOTE_FIXTURE)
    assert note.note_id == "n_123"
    assert note.reactions == {"❤️": 8}
    assert note.attachments == [{"type": "image", "url": "https://example.com/img.jpg"}]
    assert note.publication == "example"


# ── SubstackUser ───────────────────────────────────────────────────────────────

_USER_FIXTURE: dict = {
    "user_id": "999",
    "username": "alice",
    "full_name": "Alice Smith",
    "biography": "AI researcher",
    "profile_pic_url": "https://example.com/pic.jpg",
    "url": "https://substack.com/@alice",
    "date_joined": "2020-01-01",
    "follower_count": 5000,
    "subscriber_count": 1200,
    "subscriber_count_label": "1.2K",
    "bestseller_tier": 1000,
    "is_bestseller": True,
    "twitter_handle": "alice",
    "leaderboard": {"rank": 42, "category": "technology"},
}


def test_substack_user_leaderboard_field() -> None:
    user = SubstackUser.model_validate(_USER_FIXTURE)
    assert user.leaderboard == {"rank": 42, "category": "technology"}


# ── ActivityItem ───────────────────────────────────────────────────────────────

_ACTIVITY_FIXTURE: dict = {
    "note_id": "n_456",
    "type": "note",
    "body": "An activity note.",
    "date": "2026-12-25T10:00:00Z",
    "author": "alice",
    "author_name": "Alice Smith",
    "author_id": "999",
    "author_url": "https://substack.com/@alice",
    "source": "substack.com",
    "domain": "example.substack.com",
    "likes": 10,
    "replies": 2,
    "restacks": 1,
    "reactions": {"❤️": 3},
    "lang": "en",
    "attachments": [],
    "publication": "example",
    "url": "https://substack.com/p/note/n_456",
    "post_type": None,
}


def test_activity_item_all_documented_fields() -> None:
    item = ActivityItem.model_validate(_ACTIVITY_FIXTURE)
    assert item.author == "alice"
    assert item.source == "substack.com"
    assert item.domain == "example.substack.com"
    assert item.reactions == {"❤️": 3}
    assert item.attachments == []
    assert item.publication == "example"


# ── PostComment ────────────────────────────────────────────────────────────────

_COMMENT_FIXTURE: dict = {
    "comment_id": "c_789",
    "body": "Great post!",
    "date": "2026-12-25T11:00:00Z",
    "author": "bob",
    "author_name": "Bob Jones",
    "author_id": "888",
    "author_url": "https://substack.com/@bob",
    "author_pic_url": "https://example.com/bob.jpg",
    "likes": 5,
    "replies": 1,
    "restacks": 0,
    "is_author": False,
    "is_pinned": False,
    "reactions": {"👍": 2},
    "liked_by": [{"user_id": "777", "name": "Carol"}],
    "status": "published",
    "url": "https://example.substack.com/p/ai#comment-789",
    "children": [],
}


def test_post_comment_all_documented_fields() -> None:
    comment = PostComment.model_validate(_COMMENT_FIXTURE)
    assert comment.author == "bob"
    assert comment.reactions == {"👍": 2}
    assert comment.liked_by == [{"user_id": "777", "name": "Carol"}]
    assert comment.status == "published"


# ── SearchPublication ──────────────────────────────────────────────────────────

_PUBLICATION_FIXTURE: dict = {
    "publication_id": "pub_1",
    "name": "Example Newsletter",
    "subdomain": "example",
    "url": "https://example.substack.com",
    "custom_domain": None,
    "type": "newsletter",
    "language": "en",
    "description": "A tech newsletter",
    "logo_url": "https://example.com/logo.jpg",
    "logo_url_wide": "https://example.com/logo_wide.jpg",
    "cover_image_url": "https://example.com/cover.jpg",
    "author": "alice",
    "author_name": "Alice Smith",
    "author_id": "999",
    "author_url": "https://substack.com/@alice",
    "author_pic_url": "https://example.com/pic.jpg",
    "subscriber_count": 1200,
    "subscriber_count_label": "1.2K",
    "ranking_detail": {"rank": 5, "board": "top"},
    "paid_enabled": True,
    "paid_subscriber_band": "100-500",
    "paid_subscriber_floor": 100,
    "bestseller_tier": 1000,
    "is_bestseller": True,
    "plans": [{"interval": "month", "amount": 8.0, "currency": "USD"}],
    "founding_plan_name": "Founding Member",
    "twitter_handle": "example",
    "has_podcast": False,
    "podcast": None,
    "sections": [],
    "has_recommendations": True,
    "has_chat": False,
    "created_at": "2020-01-01T00:00:00Z",
    "first_post_date": "2020-01-15T00:00:00Z",
    "source": "substack.com",
    "domain": "example.substack.com",
}


def test_search_publication_all_documented_fields() -> None:
    pub = SearchPublication.model_validate(_PUBLICATION_FIXTURE)
    assert pub.author == "alice"
    assert pub.ranking_detail == {"rank": 5, "board": "top"}
    assert pub.paid_enabled is True
    assert pub.paid_subscriber_band == "100-500"
    assert pub.paid_subscriber_floor == 100
    assert len(pub.plans) == 1
    assert pub.plans[0].interval == "month"
    assert pub.plans[0].amount == 8.0
    assert pub.founding_plan_name == "Founding Member"
    assert pub.has_recommendations is True
    assert pub.has_chat is False
    assert pub.first_post_date == "2020-01-15T00:00:00Z"
    assert pub.source == "substack.com"
    assert pub.domain == "example.substack.com"


# ── CategoryFeedItem ───────────────────────────────────────────────────────────

_FEED_ITEM_FIXTURE: dict = {
    "type": "note",
    "note_id": "n_999",
    "body": "A feed note.",
    "date": "2026-12-25T10:00:00Z",
    "author": "alice",
    "author_name": "Alice Smith",
    "author_id": "999",
    "author_url": "https://substack.com/@alice",
    "author_pic_url": "https://example.com/pic.jpg",
    "author_bestseller_tier": 1000,
    "source": "substack.com",
    "domain": "example.substack.com",
    "likes": 20,
    "replies": 3,
    "restacks": 2,
    "reactions": {"❤️": 5},
    "lang": "en",
    "attachments": [],
    "publication": "example",
    "url": "https://substack.com/p/note/n_999",
    "post_type": None,
}


def test_category_feed_item_all_documented_fields() -> None:
    item = CategoryFeedItem.model_validate(_FEED_ITEM_FIXTURE)
    assert item.reactions == {"❤️": 5}
    assert item.attachments == []
    assert item.publication == "example"


def test_category_feed_result_has_category_object() -> None:
    result = CategoryFeedResult.model_validate({
        "category": {"category_id": 4, "name": "Technology"},
        "sort_by": "top",
        "pages": 1,
        "count": 1,
        "items": [_FEED_ITEM_FIXTURE],
    })
    assert result.category is not None
    assert result.category.category_id == "4"
    assert result.category.name == "Technology"
