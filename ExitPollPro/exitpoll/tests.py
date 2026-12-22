from django.conf import settings
from django.test import Client, TestCase
from django.urls import reverse

from exitpoll.models import ConstituencyResult, ExitPoll, Feedback, MLResult, State
from exitpoll.services.analytics import (
    filter_constituency_results,
    get_dashboard_context,
    serialize_results_to_csv,
)
from exitpoll.services.ml_pipeline import (
    _parse_indian_currency,
    load_and_engineer_features,
)


class ExitPollBaseTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.state_up = State.objects.create(name="Uttar Pradesh")
        cls.state_br = State.objects.create(name="Bihar")

        ExitPoll.objects.create(state=cls.state_up, party_name="BJP", votes=900000)
        ExitPoll.objects.create(state=cls.state_up, party_name="SP", votes=450000)
        ExitPoll.objects.create(state=cls.state_br, party_name="BJP", votes=600000)

        ConstituencyResult.objects.bulk_create(
            [
                ConstituencyResult(
                    state="Uttar Pradesh",
                    constituency="Varanasi",
                    party="BJP",
                    candidate="Candidate A",
                    votes=674664,
                    winner_flag=True,
                ),
                ConstituencyResult(
                    state="Uttar Pradesh",
                    constituency="Varanasi",
                    party="SP",
                    candidate="Candidate B",
                    votes=195159,
                    winner_flag=False,
                ),
                ConstituencyResult(
                    state="Bihar",
                    constituency="Patna Sahib",
                    party="BJP",
                    candidate="Candidate C",
                    votes=607506,
                    winner_flag=True,
                ),
                ConstituencyResult(
                    state="Bihar",
                    constituency="Patna Sahib",
                    party="INC",
                    candidate="Candidate D",
                    votes=322849,
                    winner_flag=False,
                ),
            ]
        )

        MLResult.objects.create(
            model_name="Logistic Regression",
            accuracy=0.8540,
            precision=0.6992,
            recall=0.7963,
            f1_score=0.7446,
            roc_auc=0.8921,
            cv_mean=0.7148,
            cv_std=0.0263,
            train_size=1614,
            test_size=404,
            feature_importances={"Party Group": 45.2, "Log Assets": 21.5},
            confusion_matrix_data=[[259, 37], [22, 86]],
            is_best=True,
        )


class AnalyticsServiceTests(ExitPollBaseTestCase):
    def test_national_dashboard_context(self):
        ctx = get_dashboard_context()
        self.assertEqual(ctx["total_votes"], 674664 + 195159 + 607506 + 322849)
        self.assertEqual(ctx["total_constituencies"], 2)
        self.assertEqual(ctx["leading_party"], "BJP")
        self.assertIsNone(ctx["constituency_summary"])
        self.assertEqual(ctx["best_model"]["model_name"], "Logistic Regression")
        self.assertEqual(ctx["best_model"]["accuracy"], 85.4)

    def test_constituency_margin_calculation(self):
        ctx = get_dashboard_context(
            selected_state="Uttar Pradesh",
            selected_constituency="Varanasi",
        )
        summary = ctx["constituency_summary"]
        self.assertIsNotNone(summary)
        self.assertEqual(summary["winner_party"], "BJP")
        self.assertEqual(summary["margin"], 674664 - 195159)

    def test_filter_and_csv_export(self):
        qs = filter_constituency_results(state="Bihar", winners_only=True)
        self.assertEqual(qs.count(), 1)
        csv_text = serialize_results_to_csv(qs)
        self.assertIn("Patna Sahib", csv_text)
        self.assertIn("Candidate C", csv_text)


class ViewsAndApiTests(ExitPollBaseTestCase):
    def setUp(self):
        self.client = Client()

    def test_dashboard_view_renders_live_metrics(self):
        res = self.client.get(reverse("ml_dashboard"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Logistic Regression")
        self.assertContains(res, "85.4%")

    def test_report_view_renders(self):
        res = self.client.get(reverse("report_page"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Verified ML Model Benchmarks")

    def test_raw_data_view_and_csv_export(self):
        res = self.client.get(reverse("raw_data_dashboard"), {"q": "Varanasi"})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Candidate A")
        self.assertNotContains(res, "Candidate C")

        csv_res = self.client.get(
            reverse("raw_data_dashboard"), {"state": "Bihar", "export": "csv"}
        )
        self.assertEqual(csv_res.status_code, 200)
        self.assertEqual(csv_res["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(b"Patna Sahib", csv_res.content)

    def test_feedback_post_validation_and_persistence(self):
        # Invalid short message should not save
        bad_res = self.client.post(
            reverse("feedback_page"),
            {"name": "Ravi", "email": "ravi@example.com", "message": "Hi"},
        )
        self.assertEqual(bad_res.status_code, 200)
        self.assertEqual(Feedback.objects.count(), 0)

        # Valid submission saves and redirects (PRG)
        good_res = self.client.post(
            reverse("feedback_page"),
            {
                "name": "Ravi Singh",
                "email": "ravi@example.com",
                "message": "Great election analytics dashboard with real ML benchmarks!",
            },
        )
        self.assertEqual(good_res.status_code, 302)
        self.assertEqual(Feedback.objects.count(), 1)

    def test_health_and_json_api_endpoints(self):
        health = self.client.get(reverse("health_check"))
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")

        summary = self.client.get(reverse("api_summary"), {"state": "Bihar"})
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json()["kpis"]["leading_party"], "BJP")

        constituencies = self.client.get(
            reverse("api_constituencies"), {"winners": "1", "page_size": "10"}
        )
        self.assertEqual(constituencies.status_code, 200)
        self.assertEqual(constituencies.json()["count"], 2)

        ml_api = self.client.get(reverse("api_ml_metrics"))
        self.assertEqual(ml_api.status_code, 200)
        self.assertEqual(ml_api.json()["count"], 1)


class MLPipelineTests(TestCase):
    def test_currency_parser(self):
        self.assertEqual(_parse_indian_currency("Rs 1,25,000\n~ 1 Lacs+"), 125000.0)
        self.assertEqual(_parse_indian_currency("Nil"), 0.0)
        self.assertEqual(_parse_indian_currency("Not Available"), 0.0)

    def test_feature_engineering_has_no_vote_leakage(self):
        if not settings.ELECTION_DATASET_PATH.is_file():
            self.skipTest("Raw 2019 dataset CSV not present")
        X, y = load_and_engineer_features(settings.ELECTION_DATASET_PATH)
        self.assertGreater(len(X), 1500)
        self.assertEqual(len(X), len(y))
        for col in X.columns:
            self.assertNotIn("vote", col.lower())
            self.assertNotIn("winner", col.lower())
