from django.conf import settings
from django.core.management.base import BaseCommand

from exitpoll.services.ml_pipeline import train_and_persist_models


class Command(BaseCommand):
    help = "Train and evaluate leak-free ML winner-prediction models and save results to MLResult."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dataset",
            type=str,
            default=str(settings.ELECTION_DATASET_PATH),
            help="Path to india_2019_raw.csv",
        )
        parser.add_argument(
            "--no-artifacts",
            action="store_true",
            help="Skip writing confusion matrix PNGs and joblib model artifacts.",
        )

    def handle(self, *args, **options):
        self.stdout.write("Training candidate winner-prediction models (5-fold Stratified CV)...")
        results = train_and_persist_models(
            csv_path=options["dataset"],
            save_artifacts=not options["no_artifacts"],
        )

        self.stdout.write("")
        header = f"{'Model':<22} {'Accuracy':>9} {'Precision':>10} {'Recall':>8} {'F1':>8} {'ROC-AUC':>9} {'5-Fold CV F1':>16}"
        self.stdout.write(header)
        self.stdout.write("-" * len(header))
        for r in results:
            badge = " *" if r["is_best"] else ""
            self.stdout.write(
                f"{r['model_name'] + badge:<22} "
                f"{r['accuracy']*100:>8.2f}% "
                f"{r['precision']*100:>9.2f}% "
                f"{r['recall']*100:>7.2f}% "
                f"{r['f1_score']*100:>7.2f}% "
                f"{r['roc_auc']*100:>8.2f}% "
                f"{r['cv_mean']*100:>7.2f}% ± {r['cv_std']*100:>4.2f}%"
            )
        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                f"Persisted {len(results)} model evaluations to MLResult (* = best model)."
            )
        )
