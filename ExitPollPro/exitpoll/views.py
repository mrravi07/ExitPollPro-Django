import logging

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Sum
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from .forms import FeedbackForm
from .models import ConstituencyResult, Feedback, MLResult, State
from .services.analytics import (
    filter_constituency_results,
    get_dashboard_context,
    get_latest_ml_results,
    serialize_results_to_csv,
)

logger = logging.getLogger("exitpoll.views")


@require_GET
def ml_dashboard(request: HttpRequest) -> HttpResponse:
    """Main election analytics and ML prediction dashboard."""
    selected_state = request.GET.get("state", "").strip()
    selected_constituency = request.GET.get("constituency", "").strip()

    context = get_dashboard_context(
        selected_state=selected_state,
        selected_constituency=selected_constituency,
    )
    context["active_nav"] = "dashboard"
    return render(request, "ml_dashboard.html", context)


@require_GET
def report_page(request: HttpRequest) -> HttpResponse:
    """Architecture, methodology, and live ML evaluation report."""
    ml_models = get_latest_ml_results()
    best_model = next((m for m in ml_models if m["is_best"]), ml_models[0] if ml_models else None)
    totals = ConstituencyResult.objects.aggregate(total_votes=Sum("votes"))

    context = {
        "active_nav": "report",
        "ml_models": ml_models,
        "best_model": best_model,
        "total_states": State.objects.count(),
        "total_records": ConstituencyResult.objects.count(),
        "total_constituencies": ConstituencyResult.objects.values("constituency").distinct().count(),
        "total_parties": ConstituencyResult.objects.values("party").distinct().count(),
        "total_votes": totals["total_votes"] or 0,
    }
    return render(request, "report.html", context)


@require_http_methods(["GET", "POST"])
def feedback_page(request: HttpRequest) -> HttpResponse:
    """Validated feedback form with Post/Redirect/Get and persistence."""
    if request.method == "POST":
        form = FeedbackForm(request.POST)
        if form.is_valid():
            feedback = form.save()
            logger.info("Saved feedback #%s from %s", feedback.id, feedback.email)
            messages.success(
                request,
                f"Thank you, {feedback.name}! Your feedback has been recorded.",
            )
            return redirect("feedback_page")
    else:
        form = FeedbackForm()

    context = {
        "active_nav": "feedback",
        "form": form,
        "feedback_count": Feedback.objects.count(),
        "recent_feedback": Feedback.objects.only("name", "message", "submitted_at")[:5],
    }
    return render(request, "feedback.html", context)


@require_GET
def raw_data_dashboard(request: HttpRequest) -> HttpResponse:
    """Searchable, filterable, paginated raw 2019 Lok Sabha results with CSV export."""
    query = request.GET.get("q", "").strip()
    state = request.GET.get("state", "").strip()
    party = request.GET.get("party", "").strip()
    winners_only = request.GET.get("winners", "").strip().lower() in {"1", "true", "yes", "on"}
    sort = request.GET.get("sort", "-votes").strip()

    filtered_qs = filter_constituency_results(
        query=query,
        state=state,
        party=party,
        winners_only=winners_only,
        sort=sort,
    )

    if request.GET.get("export", "").strip().lower() == "csv":
        csv_data = serialize_results_to_csv(filtered_qs)
        response = HttpResponse(csv_data, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="exitpollpro_2019_results.csv"'
        return response

    filtered_votes = filtered_qs.aggregate(total=Sum("votes"))["total"] or 0
    paginator = Paginator(filtered_qs, 25)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    states = list(
        ConstituencyResult.objects.values_list("state", flat=True).distinct().order_by("state")
    )
    parties = list(
        ConstituencyResult.objects.values_list("party", flat=True).distinct().order_by("party")
    )

    context = {
        "active_nav": "raw_data",
        "page_obj": page_obj,
        "results": page_obj.object_list,
        "total_filtered": paginator.count,
        "filtered_votes": filtered_votes,
        "states": states,
        "parties": parties,
        "query": query,
        "selected_state": state,
        "selected_party": party,
        "winners_only": winners_only,
        "sort": sort,
    }
    return render(request, "raw_data_dashboard.html", context)


# ---------------------------------------------------------------------------
# JSON REST API Endpoints & Health Check
# ---------------------------------------------------------------------------


@require_GET
def health_check(request: HttpRequest) -> JsonResponse:
    """Liveness and database readiness probe for container/cloud orchestration."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse(
            {
                "status": "ok",
                "database": "connected",
                "records": {
                    "states": State.objects.count(),
                    "constituency_results": ConstituencyResult.objects.count(),
                    "ml_models": MLResult.objects.count(),
                },
            }
        )
    except Exception as exc:
        logger.exception("Health check failed: %s", exc)
        return JsonResponse(
            {"status": "error", "database": "unavailable"},
            status=503,
        )


@require_GET
def api_summary(request: HttpRequest) -> JsonResponse:
    """Return aggregated election KPIs, top parties, and best ML model metrics."""
    selected_state = request.GET.get("state", "").strip()
    selected_constituency = request.GET.get("constituency", "").strip()
    data = get_dashboard_context(
        selected_state=selected_state,
        selected_constituency=selected_constituency,
    )
    best_model = data["best_model"]
    if best_model:
        best_model = {
            **best_model,
            "trained_at": best_model["trained_at"].isoformat()
            if best_model.get("trained_at")
            else None,
        }

    return JsonResponse(
        {
            "filters": {
                "state": selected_state or None,
                "constituency": selected_constituency or None,
            },
            "kpis": {
                "total_votes": data["total_votes"],
                "total_candidates": data["total_candidates"],
                "total_constituencies": data["total_constituencies"],
                "total_parties": data["total_parties"],
                "leading_party": data["leading_party"],
                "leading_vote_share_pct": data["leading_vote_share"],
            },
            "constituency_summary": data["constituency_summary"],
            "party_leaderboard": data["party_leaderboard"],
            "best_model": best_model,
        }
    )


@require_GET
def api_constituencies(request: HttpRequest) -> JsonResponse:
    """Return paginated, filterable constituency results as JSON."""
    query = request.GET.get("q", "").strip()
    state = request.GET.get("state", "").strip()
    party = request.GET.get("party", "").strip()
    winners_only = request.GET.get("winners", "").strip().lower() in {"1", "true", "yes"}
    sort = request.GET.get("sort", "-votes").strip()

    try:
        page_size = min(max(int(request.GET.get("page_size", 25)), 1), 100)
    except ValueError:
        page_size = 25

    qs = filter_constituency_results(
        query=query,
        state=state,
        party=party,
        winners_only=winners_only,
        sort=sort,
    )
    paginator = Paginator(qs, page_size)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    items = [
        {
            "id": row.id,
            "state": row.state,
            "constituency": row.constituency,
            "party": row.party,
            "candidate": row.candidate,
            "votes": row.votes,
            "winner": row.winner_flag,
        }
        for row in page_obj.object_list
    ]

    return JsonResponse(
        {
            "count": paginator.count,
            "num_pages": paginator.num_pages,
            "page": page_obj.number,
            "page_size": page_size,
            "results": items,
        }
    )


@require_GET
def api_ml_metrics(request: HttpRequest) -> JsonResponse:
    """Return all evaluated ML classification models and their live metrics."""
    models_data = [
        {
            **m,
            "trained_at": m["trained_at"].isoformat() if m.get("trained_at") else None,
        }
        for m in get_latest_ml_results()
    ]
    return JsonResponse({"count": len(models_data), "models": models_data})
