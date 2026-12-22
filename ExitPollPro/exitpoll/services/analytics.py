"""Optimized ORM analytics and reporting service for ExitPollPro."""

from __future__ import annotations

import csv
import io
from typing import Any

from django.db.models import Count, Q, QuerySet, Sum

from exitpoll.models import ConstituencyResult, MLResult, State


def get_dashboard_context(
    selected_state: str = "",
    selected_constituency: str = "",
    top_n: int = 8,
) -> dict[str, Any]:
    """
    Build dashboard KPIs, filter options, and chart payloads using single-pass
    SQL aggregations (zero N+1 queries).
    """
    all_states = list(
        State.objects.order_by("name").values_list("name", flat=True)
    )
    if not all_states:
        all_states = list(
            ConstituencyResult.objects.values_list("state", flat=True)
            .distinct()
            .order_by("state")
        )

    qs: QuerySet[ConstituencyResult] = ConstituencyResult.objects.all()

    if selected_state:
        qs = qs.filter(state=selected_state)
        all_constituencies = list(
            qs.values_list("constituency", flat=True)
            .distinct()
            .order_by("constituency")
        )
    else:
        all_constituencies = list(
            ConstituencyResult.objects.values_list("constituency", flat=True)
            .distinct()
            .order_by("constituency")
        )

    if selected_constituency:
        qs = qs.filter(constituency=selected_constituency)

    # Single-pass KPI aggregation
    kpis = qs.aggregate(
        total_votes=Sum("votes"),
        total_candidates=Count("id"),
        total_constituencies=Count("constituency", distinct=True),
        total_parties=Count("party", distinct=True),
    )
    total_votes = kpis["total_votes"] or 0
    total_candidates = kpis["total_candidates"] or 0
    total_constituencies = kpis["total_constituencies"] or 0
    total_parties = kpis["total_parties"] or 0

    # Single-pass party aggregation (votes + seats won + candidates)
    party_rows = list(
        qs.values("party")
        .annotate(
            total_votes=Sum("votes"),
            seats_won=Count("id", filter=Q(winner_flag=True)),
            candidates=Count("id"),
        )
        .order_by("-total_votes")[:top_n]
    )

    chart_labels: list[str] = []
    chart_votes: list[int] = []
    chart_seats: list[int] = []
    chart_vote_shares: list[float] = []
    party_leaderboard: list[dict[str, Any]] = []

    for row in party_rows:
        p_votes = row["total_votes"] or 0
        vote_share = round((p_votes / total_votes) * 100, 2) if total_votes else 0.0
        chart_labels.append(row["party"])
        chart_votes.append(p_votes)
        chart_seats.append(row["seats_won"])
        chart_vote_shares.append(vote_share)
        party_leaderboard.append(
            {
                "party": row["party"],
                "votes": p_votes,
                "seats_won": row["seats_won"],
                "candidates": row["candidates"],
                "vote_share": vote_share,
            }
        )

    leading_party = party_leaderboard[0]["party"] if party_leaderboard else "N/A"
    leading_vote_share = party_leaderboard[0]["vote_share"] if party_leaderboard else 0.0

    # Winner & runner-up margin when viewing a specific constituency
    constituency_summary = None
    if selected_constituency:
        top_two = list(qs.order_by("-votes")[:2])
        if top_two:
            winner = top_two[0]
            runner_up = top_two[1] if len(top_two) > 1 else None
            margin = (winner.votes - runner_up.votes) if runner_up else winner.votes
            margin_pct = round((margin / total_votes) * 100, 2) if total_votes else 0.0
            constituency_summary = {
                "winner_name": winner.candidate,
                "winner_party": winner.party,
                "winner_votes": winner.votes,
                "runner_up_name": runner_up.candidate if runner_up else None,
                "runner_up_party": runner_up.party if runner_up else None,
                "margin": margin,
                "margin_pct": margin_pct,
            }

    # Latest ML results from database (zero hardcoded metrics)
    latest_ml_models = get_latest_ml_results()
    best_model = next((m for m in latest_ml_models if m["is_best"]), None)
    if best_model is None and latest_ml_models:
        best_model = latest_ml_models[0]

    return {
        "all_states": all_states,
        "all_constituencies": all_constituencies,
        "selected_state": selected_state,
        "selected_constituency": selected_constituency,
        "total_votes": total_votes,
        "total_candidates": total_candidates,
        "total_constituencies": total_constituencies,
        "total_parties": total_parties,
        "leading_party": leading_party,
        "leading_vote_share": leading_vote_share,
        "constituency_summary": constituency_summary,
        "party_leaderboard": party_leaderboard,
        "chart_labels": chart_labels,
        "chart_votes": chart_votes,
        "chart_seats": chart_seats,
        "chart_vote_shares": chart_vote_shares,
        "ml_models": latest_ml_models,
        "best_model": best_model,
    }


def get_latest_ml_results() -> list[dict[str, Any]]:
    """Return the most recent trained record per distinct ML model."""
    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    for obj in MLResult.objects.order_by("-trained_at", "-f1_score"):
        if obj.model_name in seen:
            continue
        seen.add(obj.model_name)
        results.append(
            {
                "id": obj.id,
                "model_name": obj.model_name,
                "accuracy": round(obj.accuracy * 100, 2),
                "precision": round(obj.precision * 100, 2),
                "recall": round(obj.recall * 100, 2),
                "f1_score": round(obj.f1_score * 100, 2),
                "roc_auc": round(obj.roc_auc * 100, 2),
                "cv_mean": round(obj.cv_mean * 100, 2),
                "cv_std": round(obj.cv_std * 100, 2),
                "train_size": obj.train_size,
                "test_size": obj.test_size,
                "is_best": obj.is_best,
                "feature_importances": obj.feature_importances or {},
                "confusion_matrix_data": obj.confusion_matrix_data or [],
                "confusion_matrix_url": (
                    obj.confusion_matrix_image.url if obj.confusion_matrix_image else ""
                ),
                "trained_at": obj.trained_at,
            }
        )
    results.sort(key=lambda r: (not r["is_best"], -r["f1_score"]))
    return results


def filter_constituency_results(
    query: str = "",
    state: str = "",
    party: str = "",
    winners_only: bool = False,
    sort: str = "-votes",
) -> QuerySet[ConstituencyResult]:
    """Filter and sort constituency results for the raw data explorer and API."""
    allowed_sorts = {
        "state": "state",
        "-state": "-state",
        "constituency": "constituency",
        "-constituency": "-constituency",
        "party": "party",
        "-party": "-party",
        "votes": "votes",
        "-votes": "-votes",
    }
    order_field = allowed_sorts.get(sort, "-votes")
    qs = ConstituencyResult.objects.all()

    if query:
        q = query.strip()
        qs = qs.filter(
            Q(state__icontains=q)
            | Q(constituency__icontains=q)
            | Q(party__icontains=q)
            | Q(candidate__icontains=q)
        )
    if state:
        qs = qs.filter(state=state)
    if party:
        qs = qs.filter(party=party)
    if winners_only:
        qs = qs.filter(winner_flag=True)

    return qs.order_by(order_field, "constituency")


def serialize_results_to_csv(queryset: QuerySet[ConstituencyResult]) -> str:
    """Export a ConstituencyResult queryset to a clean UTF-8 CSV string."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["State", "Constituency", "Party", "Candidate", "Votes", "Winner"])
    for row in queryset.iterator(chunk_size=500):
        writer.writerow(
            [
                row.state,
                row.constituency,
                row.party,
                row.candidate,
                row.votes,
                "Yes" if row.winner_flag else "No",
            ]
        )
    return buffer.getvalue()
