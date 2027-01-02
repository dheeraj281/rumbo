"""
Private Pydantic models for the Substack API client.

Request param models and response models for all 17 API Direct endpoints.
Never import this module from outside src/substack/.

All models inherit _Base (extra="ignore"). IDs are always str.
Verify field names against live docs before writing any model.

Standard: docs/guides/api.md — Pydantic Conventions section
Endpoint details: docs/features/01-api-client/DESIGN.md
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True, coerce_numbers_to_str=True)


class Sentiment(_Base):
    score: float | None = None
    label: str | None = None


class SubstackAuthor(_Base):
    id: str | None = None
    name: str | None = None
    handle: str | None = None
    photo_url: str | None = None
    bio: str | None = None


class SubstackPublication(_Base):
    id: str | None = None
    name: str | None = None
    subdomain: str | None = None
    custom_domain: str | None = None
    logo_url: str | None = None
    description: str | None = None
    author_id: str | None = None


class SubstackPost(_Base):
    post_id: str | None = None
    title: str | None = None
    subtitle: str | None = None
    url: str | None = None
    slug: str | None = None
    snippet: str | None = None
    type: str | None = None
    lang: str | None = None
    date: str | None = None
    author: str | None = None
    author_name: str | None = None
    author_id: str | None = None
    author_url: str | None = None
    likes: int | None = None
    comments: int | None = None
    restacks: int | None = None
    replies: int | None = None
    is_paid: bool | None = None
    audience: str | None = None
    wordcount: int | None = None
    cover_image_url: str | None = None
    publication_id: str | None = None
    publication_url: str | None = None
    publication: str | None = None
    tags: list[Any] | None = None
    authors: list[Any] | None = None
    reactions: dict[str, Any] | None = None
    audio_url: str | None = None
    podcast_url: str | None = None
    podcast_duration: str | None = None
    podcast_image_url: str | None = None
    video_duration: str | None = None
    sentiment: Sentiment | None = None


class TrendingPostsResult(_Base):
    posts: list[SubstackPost] = Field(default_factory=list)
    count: int | None = None


class SearchPostsResult(_Base):
    posts: list[SubstackPost] = Field(default_factory=list)
    query: str | None = None
    page: int | None = None
    has_next_page: bool | None = None
    count: int | None = None


# ── User models ────────────────────────────────────────────────────────────────

class SubstackUser(_Base):
    user_id: str | None = None
    username: str | None = None
    full_name: str | None = None
    biography: str | None = None
    profile_pic_url: str | None = None
    url: str | None = None
    date_joined: str | None = None
    follower_count: int | None = None
    subscriber_count: int | None = None
    subscriber_count_label: str | None = None
    bestseller_tier: int | None = None
    is_bestseller: bool | None = None
    twitter_handle: str | None = None
    leaderboard: dict[str, Any] | None = None


class UserProfileResult(_Base):
    user: SubstackUser | None = None


class UserPostsResult(_Base):
    posts: list[SubstackPost] = Field(default_factory=list)
    count: int | None = None
    pages: int | None = None
    username: str | None = None
    user_id: str | None = None


class ActivityItem(_Base):
    note_id: str | None = None
    type: str | None = None
    body: str | None = None
    date: str | None = None
    author: str | None = None
    author_name: str | None = None
    author_id: str | None = None
    author_url: str | None = None
    source: str | None = None
    domain: str | None = None
    likes: int | None = None
    replies: int | None = None
    restacks: int | None = None
    reactions: dict[str, Any] | None = None
    lang: str | None = None
    attachments: list[Any] | None = None
    publication: str | None = None
    url: str | None = None
    post_type: str | None = None


class UserActivityResult(_Base):
    items: list[ActivityItem] = Field(default_factory=list)
    count: int | None = None
    pages: int | None = None
    username: str | None = None
    user_id: str | None = None


# ── Post models ────────────────────────────────────────────────────────────────

class SubstackPostDetail(SubstackPost):
    body_html: str | None = None
    body_text: str | None = None
    body_is_preview: bool | None = None
    prev_slug: str | None = None
    next_slug: str | None = None


class PostDetailsResult(_Base):
    post: SubstackPostDetail | None = None


class PostComment(_Base):
    comment_id: str | None = None
    body: str | None = None
    date: str | None = None
    author: str | None = None
    author_name: str | None = None
    author_id: str | None = None
    author_url: str | None = None
    author_pic_url: str | None = None
    likes: int | None = None
    replies: int | None = None
    restacks: int | None = None
    is_author: bool | None = None
    is_pinned: bool | None = None
    reactions: dict[str, Any] | None = None
    liked_by: list[Any] | None = None
    status: str | None = None
    url: str | None = None
    children: list[PostComment] = Field(default_factory=list)
    sentiment: Sentiment | None = None


PostComment.model_rebuild()


class PostCommentsResult(_Base):
    comments: list[PostComment] = Field(default_factory=list)
    post_id: str | None = None
    post_url: str | None = None
    sort_by: str | None = None
    total: int | None = None
    count: int | None = None
    truncated: bool | None = None


# ── Search models ─────────────────────────────────────────────────────────────

class PrimaryPublication(_Base):
    publication_id: str | None = None
    name: str | None = None
    subdomain: str | None = None
    url: str | None = None
    logo_url: str | None = None


class SearchUser(SubstackUser):
    paid_subscriber_band: str | None = None
    paid_subscriber_floor: int | None = None
    primary_publication: PrimaryPublication | None = None


class SearchUsersResult(_Base):
    users: list[SearchUser] = Field(default_factory=list)
    query: str | None = None
    page: int | None = None
    has_next_page: bool | None = None
    count: int | None = None


class PublicationPlan(_Base):
    interval: str | None = None
    amount: float | None = None
    currency: str | None = None


class SearchPublication(_Base):
    publication_id: str | None = None
    name: str | None = None
    subdomain: str | None = None
    url: str | None = None
    custom_domain: str | None = None
    type: str | None = None
    language: str | None = None
    description: str | None = None
    logo_url: str | None = None
    logo_url_wide: str | None = None
    cover_image_url: str | None = None
    author: str | None = None
    author_name: str | None = None
    author_id: str | None = None
    author_url: str | None = None
    author_pic_url: str | None = None
    subscriber_count: int | None = None
    subscriber_count_label: str | None = None
    ranking_detail: dict[str, Any] | None = None
    paid_enabled: bool | None = None
    paid_subscriber_band: str | None = None
    paid_subscriber_floor: int | None = None
    bestseller_tier: int | None = None
    is_bestseller: bool | None = None
    plans: list[PublicationPlan] = Field(default_factory=list)
    founding_plan_name: str | None = None
    twitter_handle: str | None = None
    has_podcast: bool | None = None
    podcast: dict[str, Any] | None = None
    sections: list[Any] | None = None
    has_recommendations: bool | None = None
    has_chat: bool | None = None
    created_at: str | None = None
    first_post_date: str | None = None
    source: str | None = None
    domain: str | None = None


class SearchPublicationsResult(_Base):
    publications: list[SearchPublication] = Field(default_factory=list)
    query: str | None = None
    page: int | None = None
    has_next_page: bool | None = None
    count: int | None = None


class SubstackNote(_Base):
    note_id: str | None = None
    body: str | None = None
    date: str | None = None
    author: str | None = None
    author_name: str | None = None
    author_id: str | None = None
    author_url: str | None = None
    author_pic_url: str | None = None
    author_bestseller_tier: int | None = None
    source: str | None = None
    domain: str | None = None
    likes: int | None = None
    replies: int | None = None
    restacks: int | None = None
    reactions: dict[str, Any] | None = None
    lang: str | None = None
    attachments: list[Any] | None = None
    publication: str | None = None
    url: str | None = None
    sentiment: Sentiment | None = None


class SearchNotesResult(_Base):
    notes: list[SubstackNote] = Field(default_factory=list)
    query: str | None = None
    sort_by: str | None = None
    pages: int | None = None
    count: int | None = None


# ── Post likes / Note models ───────────────────────────────────────────────────

class PostLiker(_Base):
    user_id: str | None = None
    full_name: str | None = None
    profile_pic_url: str | None = None
    bestseller_tier: int | None = None
    is_bestseller: bool | None = None
    primary_publication: PrimaryPublication | None = None
    url: str | None = None


class PostLikesResult(_Base):
    likes: list[PostLiker] = Field(default_factory=list)
    post_id: str | None = None
    post_url: str | None = None
    total: int | None = None
    count: int | None = None


class NoteReply(SubstackNote):
    replies_list: list[NoteReply] = Field(default_factory=list)


NoteReply.model_rebuild()


class NoteDetailsResult(_Base):
    note: SubstackNote | None = None
    replies: list[NoteReply] = Field(default_factory=list)
    count: int | None = None


# ── Publication models ─────────────────────────────────────────────────────────

class PublicationContributor(_Base):
    user_id: str | None = None
    username: str | None = None
    full_name: str | None = None
    biography: str | None = None
    profile_pic_url: str | None = None
    bestseller_tier: int | None = None
    is_byline_only: bool | None = None
    url: str | None = None


class PublicationDetail(SearchPublication):
    contributors: list[PublicationContributor] = Field(default_factory=list)


class PublicationDetailsResult(_Base):
    publication: PublicationDetail | None = None


class PublicationPostsResult(_Base):
    posts: list[SubstackPost] = Field(default_factory=list)
    publication: str | None = None
    publication_url: str | None = None
    sort_by: str | None = None
    query: str | None = None
    podcasts_only: bool | None = None
    page: int | None = None
    has_next_page: bool | None = None
    count: int | None = None


class RecommendedPublication(_Base):
    publication_id: str | None = None
    name: str | None = None
    subdomain: str | None = None
    url: str | None = None
    logo_url: str | None = None
    description: str | None = None
    author_name: str | None = None
    author_id: str | None = None
    author_url: str | None = None
    language: str | None = None
    paid_enabled: bool | None = None
    blurb: str | None = None
    date: str | None = None


class PublicationRecommendationsResult(_Base):
    publication: PrimaryPublication | None = None
    recommends: list[RecommendedPublication] = Field(default_factory=list)
    recommended_by: list[RecommendedPublication] = Field(default_factory=list)
    recommends_count: int | None = None
    recommended_by_count: int | None = None


# ── Category models ────────────────────────────────────────────────────────────

class CategoryPublication(SubstackPublication):
    rank: int | None = None
    subscriber_count: int | None = None
    subscriber_count_label: str | None = None
    bestseller_tier: int | None = None
    is_bestseller: bool | None = None


class CategoryPublicationsResult(_Base):
    publications: list[CategoryPublication] = Field(default_factory=list)
    category: str | None = None
    tier: str | None = None
    page: int | None = None
    has_next_page: bool | None = None
    count: int | None = None


class CategoryFeedCategory(_Base):
    category_id: str | None = None
    name: str | None = None


class CategoryFeedItem(_Base):
    type: str | None = None
    note_id: str | None = None
    body: str | None = None
    date: str | None = None
    author: str | None = None
    author_name: str | None = None
    author_id: str | None = None
    author_url: str | None = None
    author_pic_url: str | None = None
    author_bestseller_tier: int | None = None
    source: str | None = None
    domain: str | None = None
    likes: int | None = None
    replies: int | None = None
    restacks: int | None = None
    reactions: dict[str, Any] | None = None
    lang: str | None = None
    attachments: list[Any] | None = None
    publication: str | None = None
    url: str | None = None
    post_type: str | None = None


class CategoryFeedResult(_Base):
    category: CategoryFeedCategory | None = None
    sort_by: str | None = None
    pages: int | None = None
    count: int | None = None
    items: list[CategoryFeedItem] = Field(default_factory=list)
