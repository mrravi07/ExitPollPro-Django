from pathlib import Path
import re

import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from exitpoll.models import ConstituencyResult, ExitPoll, State


class Command(BaseCommand):
    help = "Load 2019 Lok Sabha Election CSV dataset into SQLite/PostgreSQL atomically."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dataset",
            type=str,
            default=str(settings.ELECTION_DATASET_PATH),
            help="Path to india_2019_raw.csv",
        )

    def handle(self, *args, **options):
        csv_path = Path(options["dataset"])
        if not csv_path.is_file():
            raise CommandError(f"Dataset file not found: {csv_path}")

        self.stdout.write(f"Reading election dataset from {csv_path}...")
        df = pd.read_csv(csv_path)
        df.columns = [re.sub(r"\s+", " ", col).strip().upper() for col in df.columns]

        required = {"STATE", "CONSTITUENCY", "PARTY", "NAME", "TOTAL VOTES", "WINNER"}
        missing = required - set(df.columns)
        if missing:
            raise CommandError(f"Dataset is missing required columns: {sorted(missing)}")

        df["STATE"] = df["STATE"].fillna("Unknown").astype(str).str.strip()
        df["CONSTITUENCY"] = df["CONSTITUENCY"].fillna("Unknown").astype(str).str.strip()
        df["PARTY"] = df["PARTY"].fillna("Independent").astype(str).str.strip()
        df["NAME"] = df["NAME"].fillna("Unknown").astype(str).str.strip()
        df["TOTAL VOTES"] = pd.to_numeric(df["TOTAL VOTES"], errors="coerce").fillna(0).astype(int)
        df["WINNER"] = pd.to_numeric(df["WINNER"], errors="coerce").fillna(0).astype(int)

        with transaction.atomic():
            ConstituencyResult.objects.all().delete()
            ExitPoll.objects.all().delete()
            State.objects.all().delete()

            unique_states = sorted(df["STATE"].unique())
            State.objects.bulk_create([State(name=s) for s in unique_states])
            state_map = {s.name: s for s in State.objects.all()}

            constituency_rows = [
                ConstituencyResult(
                    state=row["STATE"],
                    constituency=row["CONSTITUENCY"],
                    party=row["PARTY"],
                    candidate=row["NAME"],
                    votes=int(row["TOTAL VOTES"]),
                    winner_flag=bool(row["WINNER"]),
                )
                for _, row in df.iterrows()
            ]
            ConstituencyResult.objects.bulk_create(constituency_rows, batch_size=500)

            party_agg = (
                df.groupby(["STATE", "PARTY"], as_index=False)["TOTAL VOTES"]
                .sum()
            )
            exit_poll_rows = [
                ExitPoll(
                    state=state_map[row["STATE"]],
                    party_name=row["PARTY"],
                    votes=int(row["TOTAL VOTES"]),
                )
                for _, row in party_agg.iterrows()
            ]
            ExitPoll.objects.bulk_create(exit_poll_rows, batch_size=500)

        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {len(unique_states)} states, "
                f"{len(constituency_rows)} constituency results, and "
                f"{len(exit_poll_rows)} state-party aggregations."
            )
        )
