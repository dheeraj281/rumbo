"""Tests for src/substack/pipeline.py."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.http_client import QuotaExceededError, UpstreamError
from src.substack.analyzer import AnalyzerResult
from src.substack.discovery import DiscoveryResult
from src.substack.generator import GeneratorResult
from src.substack.pipeline import PipelineResult, run_pipeline


# ── Helpers ────────────────────────────────────────────────────────────────────

def _disc(**kw: object) -> DiscoveryResult:
    return DiscoveryResult(
        posts_saved=int(kw.get("posts_saved", 2)),
        notes_saved=int(kw.get("notes_saved", 1)),
        sources_failed=list(kw.get("sources_failed", [])),  # type: ignore[arg-type]
        run_at="2026-01-01T00:00:00Z",
    )


def _ar(**kw: object) -> AnalyzerResult:
    return AnalyzerResult(
        posts_analyzed=int(kw.get("posts_analyzed", 2)),
        notes_analyzed=int(kw.get("notes_analyzed", 1)),
        skipped=int(kw.get("skipped", 0)),
        errors=list(kw.get("errors", [])),  # type: ignore[arg-type]
    )


def _gr(**kw: object) -> GeneratorResult:
    return GeneratorResult(
        platform=str(kw.get("platform", "substack")),
        drafts_saved=int(kw.get("drafts_saved", 3)),
        skipped=int(kw.get("skipped", 0)),
        errors=list(kw.get("errors", [])),  # type: ignore[arg-type]
    )


def _quota() -> QuotaExceededError:
    return QuotaExceededError("quota exceeded", code="QUOTA_EXCEEDED", status=429)


def _upstream() -> UpstreamError:
    return UpstreamError("upstream error", code="UPSTREAM", status=503)


# ── Tests ──────────────────────────────────────────────────────────────────────

class TestRunPipeline:
    @pytest.mark.anyio
    async def test_successful_run_assembles_all_counts(self) -> None:
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(return_value=_disc(posts_saved=2, notes_saved=1))),
            patch("src.substack.pipeline.run_analyzer", new=AsyncMock(return_value=_ar(posts_analyzed=2, notes_analyzed=1))),
            patch("src.substack.pipeline.run_generator", new=AsyncMock(return_value=_gr(drafts_saved=4))),
            patch("src.substack.pipeline.storage") as mock_storage,
        ):
            result = await run_pipeline()

        assert isinstance(result, PipelineResult)
        assert result.platform == "substack"
        assert result.posts_discovered == 2
        assert result.notes_discovered == 1
        assert result.posts_analyzed == 2
        assert result.notes_analyzed == 1
        assert result.drafts_generated == 4
        assert result.skipped == 0
        assert result.status == "ok"
        assert result.errors == []
        mock_storage.save_pipeline_run.assert_called_once()

    @pytest.mark.anyio
    async def test_quota_exceeded_in_discovery_stops_immediately(self) -> None:
        mock_analyzer = AsyncMock()
        mock_gen = AsyncMock()
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(side_effect=_quota())),
            patch("src.substack.pipeline.run_analyzer", new=mock_analyzer),
            patch("src.substack.pipeline.run_generator", new=mock_gen),
            patch("src.substack.pipeline.storage") as mock_storage,
        ):
            result = await run_pipeline()

        assert result.status == "discovery_failed"
        mock_analyzer.assert_not_called()
        mock_gen.assert_not_called()
        mock_storage.save_pipeline_run.assert_called_once()

    @pytest.mark.anyio
    async def test_upstream_error_in_discovery_stops_immediately(self) -> None:
        mock_analyzer = AsyncMock()
        mock_gen = AsyncMock()
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(side_effect=_upstream())),
            patch("src.substack.pipeline.run_analyzer", new=mock_analyzer),
            patch("src.substack.pipeline.run_generator", new=mock_gen),
            patch("src.substack.pipeline.storage") as mock_storage,
        ):
            result = await run_pipeline()

        assert result.status == "discovery_failed"
        mock_analyzer.assert_not_called()
        mock_gen.assert_not_called()
        mock_storage.save_pipeline_run.assert_called_once()

    @pytest.mark.anyio
    async def test_quota_exceeded_in_analyzer_stops_generator(self) -> None:
        mock_gen = AsyncMock()
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(return_value=_disc())),
            patch("src.substack.pipeline.run_analyzer", new=AsyncMock(side_effect=_quota())),
            patch("src.substack.pipeline.run_generator", new=mock_gen),
            patch("src.substack.pipeline.storage") as mock_storage,
        ):
            result = await run_pipeline()

        assert result.status == "quota_exceeded"
        mock_gen.assert_not_called()
        mock_storage.save_pipeline_run.assert_called_once()

    @pytest.mark.anyio
    async def test_per_item_error_in_analyzer_propagates_to_result(self) -> None:
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(return_value=_disc())),
            patch("src.substack.pipeline.run_analyzer", new=AsyncMock(return_value=_ar(skipped=1, errors=["post p1: some error"], posts_analyzed=1))),
            patch("src.substack.pipeline.run_generator", new=AsyncMock(return_value=_gr())),
            patch("src.substack.pipeline.storage"),
        ):
            result = await run_pipeline()

        assert result.status == "ok"
        assert result.skipped == 1
        assert "post p1: some error" in result.errors

    @pytest.mark.anyio
    async def test_per_item_error_in_generator_propagates_to_result(self) -> None:
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(return_value=_disc())),
            patch("src.substack.pipeline.run_analyzer", new=AsyncMock(return_value=_ar())),
            patch("src.substack.pipeline.run_generator", new=AsyncMock(return_value=_gr(skipped=1, errors=["draft d1: some error"], drafts_saved=2))),
            patch("src.substack.pipeline.storage"),
        ):
            result = await run_pipeline()

        assert result.status == "ok"
        assert result.skipped == 1
        assert "draft d1: some error" in result.errors

    @pytest.mark.anyio
    async def test_save_pipeline_run_called_exactly_once_on_success(self) -> None:
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(return_value=_disc())),
            patch("src.substack.pipeline.run_analyzer", new=AsyncMock(return_value=_ar())),
            patch("src.substack.pipeline.run_generator", new=AsyncMock(return_value=_gr())),
            patch("src.substack.pipeline.storage") as mock_storage,
        ):
            await run_pipeline()

        mock_storage.save_pipeline_run.assert_called_once()

    @pytest.mark.anyio
    async def test_save_pipeline_run_called_exactly_once_on_quota_failure(self) -> None:
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(side_effect=_quota())),
            patch("src.substack.pipeline.run_analyzer"),
            patch("src.substack.pipeline.run_generator"),
            patch("src.substack.pipeline.storage") as mock_storage,
        ):
            await run_pipeline()

        mock_storage.save_pipeline_run.assert_called_once()

    @pytest.mark.anyio
    async def test_sources_failed_propagated_from_discovery(self) -> None:
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(return_value=_disc(sources_failed=["tech-ai"]))),
            patch("src.substack.pipeline.run_analyzer", new=AsyncMock(return_value=_ar())),
            patch("src.substack.pipeline.run_generator", new=AsyncMock(return_value=_gr())),
            patch("src.substack.pipeline.storage"),
        ):
            result = await run_pipeline()

        assert result.status == "ok"
        assert "tech-ai" in result.sources_failed

    @pytest.mark.anyio
    async def test_quota_exceeded_in_generator_persists_run(self) -> None:
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(return_value=_disc())),
            patch("src.substack.pipeline.run_analyzer", new=AsyncMock(return_value=_ar())),
            patch("src.substack.pipeline.run_generator", new=AsyncMock(side_effect=_quota())),
            patch("src.substack.pipeline.storage") as mock_storage,
        ):
            result = await run_pipeline()

        assert result.status == "quota_exceeded"
        mock_storage.save_pipeline_run.assert_called_once()

    @pytest.mark.anyio
    async def test_platform_passed_through_to_generator(self) -> None:
        mock_gen = AsyncMock(return_value=_gr())
        with (
            patch("src.substack.pipeline.run_discovery", new=AsyncMock(return_value=_disc())),
            patch("src.substack.pipeline.run_analyzer", new=AsyncMock(return_value=_ar())),
            patch("src.substack.pipeline.run_generator", new=mock_gen),
            patch("src.substack.pipeline.storage"),
        ):
            await run_pipeline(platform="substack")

        mock_gen.assert_called_once_with(platform="substack", user_id=1)
