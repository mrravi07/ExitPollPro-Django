from django.db import models
from django.utils import timezone


class State(models.Model):
    name = models.CharField(max_length=100, db_index=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ExitPoll(models.Model):
    state = models.ForeignKey(State, on_delete=models.CASCADE, related_name="exit_polls")
    party_name = models.CharField(max_length=100, db_index=True)
    votes = models.IntegerField()

    class Meta:
        ordering = ["-votes"]
        indexes = [
            models.Index(fields=["state", "party_name"]),
        ]

    def __str__(self) -> str:
        return f"{self.state.name} - {self.party_name}"


class ConstituencyResult(models.Model):
    state = models.CharField(max_length=200, db_index=True)
    constituency = models.CharField(max_length=200, db_index=True)
    party = models.CharField(max_length=200, db_index=True)
    candidate = models.CharField(max_length=200)
    votes = models.IntegerField()
    winner_flag = models.BooleanField(db_index=True)

    class Meta:
        ordering = ["state", "constituency", "-votes"]
        indexes = [
            models.Index(fields=["state", "constituency"]),
            models.Index(fields=["state", "party"]),
            models.Index(fields=["party", "winner_flag"]),
        ]

    def __str__(self) -> str:
        return f"{self.constituency} - {self.party}"


class MLResult(models.Model):
    model_name = models.CharField(max_length=200, db_index=True)
    accuracy = models.FloatField()
    precision = models.FloatField(default=0.0)
    recall = models.FloatField(default=0.0)
    f1_score = models.FloatField(default=0.0)
    roc_auc = models.FloatField(default=0.0)
    cv_mean = models.FloatField(default=0.0)
    cv_std = models.FloatField(default=0.0)
    train_size = models.IntegerField(default=0)
    test_size = models.IntegerField(default=0)
    feature_importances = models.JSONField(default=dict, blank=True)
    confusion_matrix_data = models.JSONField(default=list, blank=True)
    is_best = models.BooleanField(default=False, db_index=True)
    confusion_matrix_image = models.ImageField(
        upload_to="charts/confusion_matrix/",
        blank=True,
        null=True,
    )
    trained_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-trained_at", "-f1_score"]
        verbose_name = "ML Model Result"
        verbose_name_plural = "ML Model Results"

    def __str__(self) -> str:
        return f"{self.model_name} - {self.accuracy * 100:.2f}%"


class Feedback(models.Model):
    name = models.CharField(max_length=100)
    email = models.EmailField()
    message = models.TextField()
    submitted_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self) -> str:
        return f"Feedback from {self.name}"
