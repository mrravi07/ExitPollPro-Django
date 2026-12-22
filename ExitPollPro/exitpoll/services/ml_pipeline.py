"""
Leak-free Machine Learning training & evaluation pipeline for ExitPollPro.

Predicts whether a parliamentary candidate wins their constituency using ONLY
pre-election candidate & constituency attributes (excluding post-poll vote counts
to prevent target leakage). Compares Logistic Regression, Random Forest, and
Gradient Boosting via 5-fold Stratified Cross-Validation and persists metrics
and confusion matrix artifacts to the MLResult table.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import joblib
import matplotlib
import numpy as np
import pandas as pd
from django.conf import settings
from django.db import transaction
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from exitpoll.models import MLResult

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

logger = logging.getLogger("exitpoll.ml")


def _parse_indian_currency(value: Any) -> float:
    """Convert raw Indian currency strings like 'Rs 1,25,000\\n~ 1 Lacs+' to float."""
    if pd.isna(value):
        return np.nan
    text = str(value).strip()
    if not text or text.lower() in {"nil", "not available", "na", "nan", "0"}:
        return 0.0
    first_line = text.splitlines()[0]
    digits = re.sub(r"[^\d.]", "", first_line)
    if not digits:
        return 0.0
    try:
        return float(digits)
    except ValueError:
        return 0.0


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [re.sub(r"\s+", " ", col).strip().upper() for col in df.columns]
    return df


def load_and_engineer_features(csv_path: Path | str | None = None) -> tuple[pd.DataFrame, pd.Series]:
    """Load the 2019 Lok Sabha dataset and build leak-free pre-poll features."""
    path = Path(csv_path) if csv_path else Path(settings.ELECTION_DATASET_PATH)
    if not path.is_file():
        raise FileNotFoundError(f"Election dataset not found at: {path}")

    df = _normalize_columns(pd.read_csv(path))

    # Exclude NOTA rows (not a real candidate)
    if "PARTY" in df.columns:
        df = df[df["PARTY"].astype(str).str.strip().str.upper() != "NOTA"].copy()

    # Target: WINNER (0 or 1)
    y = pd.to_numeric(df["WINNER"], errors="coerce").fillna(0).astype(int)

    # Numeric feature cleaning
    age = pd.to_numeric(df.get("AGE"), errors="coerce")
    criminal_cases = pd.to_numeric(df.get("CRIMINAL CASES"), errors="coerce").fillna(0)
    assets_raw = df.get("ASSETS", pd.Series(0, index=df.index)).apply(_parse_indian_currency)
    liabilities_raw = df.get("LIABILITIES", pd.Series(0, index=df.index)).apply(
        _parse_indian_currency
    )
    total_electors = pd.to_numeric(df.get("TOTAL ELECTORS"), errors="coerce")

    # Engineered domain features (strictly pre-election)
    log_assets = np.log1p(np.clip(assets_raw.fillna(0), 0, None))
    log_liabilities = np.log1p(np.clip(liabilities_raw.fillna(0), 0, None))
    asset_to_liability = np.log1p(
        np.clip(assets_raw.fillna(0), 0, None) / (np.clip(liabilities_raw.fillna(0), 0, None) + 1.0)
    )
    has_criminal_record = (criminal_cases > 0).astype(int)
    contestants_in_seat = df.groupby(["STATE", "CONSTITUENCY"])["NAME"].transform("count")

    # Group rare parties (<10 candidates) into OTHER to control dimensionality
    party_clean = df["PARTY"].astype(str).str.strip()
    party_counts = party_clean.value_counts()
    major_parties = set(party_counts[party_counts >= 10].index)
    party_grouped = party_clean.where(party_clean.isin(major_parties), "OTHER")

    features = pd.DataFrame(
        {
            "state": df["STATE"].astype(str).str.strip(),
            "party_group": party_grouped,
            "gender": df.get("GENDER", pd.Series("UNKNOWN", index=df.index))
            .fillna("UNKNOWN")
            .astype(str)
            .str.strip(),
            "category": df.get("CATEGORY", pd.Series("UNKNOWN", index=df.index))
            .fillna("UNKNOWN")
            .astype(str)
            .str.strip(),
            "education": df.get("EDUCATION", pd.Series("UNKNOWN", index=df.index))
            .fillna("UNKNOWN")
            .astype(str)
            .str.strip(),
            "age": age,
            "criminal_cases": criminal_cases,
            "has_criminal_record": has_criminal_record,
            "log_assets": log_assets,
            "log_liabilities": log_liabilities,
            "asset_to_liability": asset_to_liability,
            "total_electors": total_electors,
            "contestants_in_seat": contestants_in_seat,
        },
        index=df.index,
    )

    return features, y


def _build_preprocessor(
    numeric_cols: list[str], categorical_cols: list[str]
) -> ColumnTransformer:
    numeric_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("num", numeric_pipe, numeric_cols),
            ("cat", categorical_pipe, categorical_cols),
        ]
    )


def _extract_feature_importances(
    pipeline: Pipeline, numeric_cols: list[str], categorical_cols: list[str]
) -> dict[str, float]:
    """Aggregate encoded feature importances/coefficients back to readable feature groups."""
    preprocessor: ColumnTransformer = pipeline.named_steps["preprocessor"]
    clf = pipeline.named_steps["classifier"]

    if hasattr(clf, "feature_importances_"):
        raw_scores = np.abs(clf.feature_importances_)
    elif hasattr(clf, "coef_"):
        raw_scores = np.abs(clf.coef_[0])
    else:
        return {}

    feature_names = list(preprocessor.get_feature_names_out())
    grouped: dict[str, float] = {}
    for fname, score in zip(feature_names, raw_scores):
        if fname.startswith("num__"):
            base = fname.replace("num__", "")
        elif fname.startswith("cat__"):
            rest = fname.replace("cat__", "")
            base = next((c for c in categorical_cols if rest.startswith(f"{c}_")), rest)
        else:
            base = fname
        label = base.replace("_", " ").title()
        grouped[label] = grouped.get(label, 0.0) + float(score)

    total = sum(grouped.values()) or 1.0
    normalized = {
        k: round((v / total) * 100, 2)
        for k, v in sorted(grouped.items(), key=lambda kv: kv[1], reverse=True)[:8]
    }
    return normalized


def _save_confusion_matrix_chart(
    cm: np.ndarray, model_name: str, accuracy: float, output_dir: Path
) -> str:
    """Render a dark-themed confusion matrix PNG and return its relative media path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "_", model_name.lower()).strip("_")
    filename = f"{slug}_cm.png"
    full_path = output_dir / filename

    fig, ax = plt.subplots(figsize=(4.6, 3.8), dpi=140)
    fig.patch.set_facecolor("#1E293B")
    ax.set_facecolor("#1E293B")

    im = ax.imshow(cm, interpolation="nearest", cmap="Blues")
    ax.set_title(
        f"{model_name}\nAccuracy: {accuracy * 100:.2f}%",
        color="#F8FAFC",
        fontsize=11,
        fontweight="bold",
        pad=12,
    )
    ticks = ["Non-Winner", "Winner"]
    ax.set_xticks([0, 1], labels=ticks, color="#CBD5E1", fontsize=9)
    ax.set_yticks([0, 1], labels=ticks, color="#CBD5E1", fontsize=9)
    ax.set_xlabel("Predicted Label", color="#94A3B8", fontsize=9, labelpad=6)
    ax.set_ylabel("Actual Label", color="#94A3B8", fontsize=9, labelpad=6)

    thresh = cm.max() / 2.0 if cm.max() else 0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            text_color = "#0F172A" if cm[i, j] > thresh else "#F8FAFC"
            ax.text(
                j,
                i,
                f"{int(cm[i, j])}",
                ha="center",
                va="center",
                color=text_color,
                fontsize=12,
                fontweight="bold",
            )

    for spine in ax.spines.values():
        spine.set_color("#334155")

    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04).ax.yaxis.set_tick_params(
        color="#94A3B8", labelcolor="#94A3B8"
    )
    plt.tight_layout()
    fig.savefig(full_path, facecolor=fig.get_facecolor(), edgecolor="none")
    plt.close(fig)

    return f"charts/confusion_matrix/{filename}"


def train_and_persist_models(
    csv_path: Path | str | None = None,
    save_artifacts: bool = True,
) -> list[dict[str, Any]]:
    """
    Train, evaluate, and persist 3 candidate-winner classification models.
    Returns a list of metric dictionaries sorted by F1 score descending.
    """
    X, y = load_and_engineer_features(csv_path)

    categorical_cols = ["state", "party_group", "gender", "category", "education"]
    numeric_cols = [c for c in X.columns if c not in categorical_cols]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=42
    )

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    candidates = {
        "Logistic Regression": LogisticRegression(
            max_iter=1000, class_weight="balanced", C=1.0, random_state=42
        ),
        "Random Forest": RandomForestClassifier(
            n_estimators=200,
            max_depth=12,
            min_samples_leaf=3,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        ),
        "Gradient Boosting": GradientBoostingClassifier(
            n_estimators=150,
            learning_rate=0.08,
            max_depth=3,
            random_state=42,
        ),
    }

    evaluated: list[dict[str, Any]] = []
    trained_pipelines: dict[str, Pipeline] = {}

    for model_name, estimator in candidates.items():
        pipe = Pipeline(
            steps=[
                ("preprocessor", _build_preprocessor(numeric_cols, categorical_cols)),
                ("classifier", estimator),
            ]
        )
        cv_scores = cross_val_score(pipe, X_train, y_train, cv=cv, scoring="f1")
        pipe.fit(X_train, y_train)

        y_pred = pipe.predict(X_test)
        y_proba = (
            pipe.predict_proba(X_test)[:, 1]
            if hasattr(pipe, "predict_proba")
            else y_pred.astype(float)
        )

        acc = float(accuracy_score(y_test, y_pred))
        prec = float(precision_score(y_test, y_pred, zero_division=0))
        rec = float(recall_score(y_test, y_pred, zero_division=0))
        f1 = float(f1_score(y_test, y_pred, zero_division=0))
        auc = float(roc_auc_score(y_test, y_proba))
        cm = confusion_matrix(y_test, y_pred)
        importances = _extract_feature_importances(pipe, numeric_cols, categorical_cols)

        rel_img_path = ""
        if save_artifacts:
            rel_img_path = _save_confusion_matrix_chart(
                cm, model_name, acc, Path(settings.ML_ARTIFACTS_DIR)
            )

        trained_pipelines[model_name] = pipe
        evaluated.append(
            {
                "model_name": model_name,
                "accuracy": acc,
                "precision": prec,
                "recall": rec,
                "f1_score": f1,
                "roc_auc": auc,
                "cv_mean": float(cv_scores.mean()),
                "cv_std": float(cv_scores.std()),
                "train_size": int(len(X_train)),
                "test_size": int(len(X_test)),
                "feature_importances": importances,
                "confusion_matrix_data": cm.tolist(),
                "confusion_matrix_image": rel_img_path,
                "is_best": False,
            }
        )

    evaluated.sort(key=lambda r: (r["f1_score"], r["roc_auc"]), reverse=True)
    if evaluated:
        evaluated[0]["is_best"] = True

    # Persist best model artifact for reproducible inference
    if save_artifacts and evaluated:
        models_dir = Path(settings.MEDIA_ROOT) / "models"
        models_dir.mkdir(parents=True, exist_ok=True)
        best_name = evaluated[0]["model_name"]
        joblib.dump(
            trained_pipelines[best_name],
            models_dir / "best_winner_classifier.joblib",
        )

    # Atomically refresh MLResult table
    with transaction.atomic():
        MLResult.objects.all().delete()
        MLResult.objects.bulk_create(
            [
                MLResult(
                    model_name=row["model_name"],
                    accuracy=row["accuracy"],
                    precision=row["precision"],
                    recall=row["recall"],
                    f1_score=row["f1_score"],
                    roc_auc=row["roc_auc"],
                    cv_mean=row["cv_mean"],
                    cv_std=row["cv_std"],
                    train_size=row["train_size"],
                    test_size=row["test_size"],
                    feature_importances=row["feature_importances"],
                    confusion_matrix_data=row["confusion_matrix_data"],
                    is_best=row["is_best"],
                    confusion_matrix_image=row["confusion_matrix_image"],
                )
                for row in evaluated
            ]
        )

    logger.info(
        "Trained %d models. Best: %s (Acc=%.2f%%, F1=%.2f%%, AUC=%.2f%%)",
        len(evaluated),
        evaluated[0]["model_name"],
        evaluated[0]["accuracy"] * 100,
        evaluated[0]["f1_score"] * 100,
        evaluated[0]["roc_auc"] * 100,
    )
    return evaluated
