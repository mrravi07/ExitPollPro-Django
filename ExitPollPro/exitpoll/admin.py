from django.contrib import admin
from .models import ConstituencyResult, ExitPoll, Feedback, MLResult, State

admin.site.site_header = "ExitPollPro Administration"
admin.site.site_title = "ExitPollPro Admin"
admin.site.index_title = "Election Analytics & ML Management"


@admin.register(State)
class StateAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)
    ordering = ("name",)


@admin.register(ExitPoll)
class ExitPollAdmin(admin.ModelAdmin):
    list_display = ("state", "party_name", "votes")
    list_filter = ("state", "party_name")
    search_fields = ("state__name", "party_name")
    ordering = ("-votes",)
    list_select_related = ("state",)
    list_per_page = 50


@admin.register(ConstituencyResult)
class ConstituencyResultAdmin(admin.ModelAdmin):
    list_display = ("constituency", "state", "party", "candidate", "votes", "winner_flag")
    list_filter = ("state", "winner_flag", "party")
    search_fields = ("constituency", "state", "party", "candidate")
    ordering = ("state", "constituency", "-votes")
    list_per_page = 50


@admin.register(MLResult)
class MLResultAdmin(admin.ModelAdmin):
    list_display = (
        "model_name",
        "accuracy_pct",
        "f1_pct",
        "roc_auc_pct",
        "cv_pct",
        "is_best",
        "trained_at",
    )
    list_filter = ("is_best", "model_name")
    readonly_fields = ("trained_at",)
    ordering = ("-trained_at", "-f1_score")

    @admin.display(description="Accuracy")
    def accuracy_pct(self, obj: MLResult) -> str:
        return f"{obj.accuracy * 100:.2f}%"

    @admin.display(description="F1 Score")
    def f1_pct(self, obj: MLResult) -> str:
        return f"{obj.f1_score * 100:.2f}%"

    @admin.display(description="ROC AUC")
    def roc_auc_pct(self, obj: MLResult) -> str:
        return f"{obj.roc_auc * 100:.2f}%"

    @admin.display(description="5-Fold CV")
    def cv_pct(self, obj: MLResult) -> str:
        return f"{obj.cv_mean * 100:.2f}% ± {obj.cv_std * 100:.2f}%"


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "short_message", "submitted_at")
    search_fields = ("name", "email", "message")
    readonly_fields = ("submitted_at",)
    ordering = ("-submitted_at",)

    @admin.display(description="Message")
    def short_message(self, obj: Feedback) -> str:
        return obj.message[:80] + ("..." if len(obj.message) > 80 else "")
