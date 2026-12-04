import json
import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DATA_SCRIPT = ROOT / "frontend" / "js" / "data.js"
NODE = shutil.which("node")


NODE_HARNESS = """
const fs = require("fs");
const vm = require("vm");

const source = fs.readFileSync(process.argv[1], "utf8");
const sandbox = {
    window: {},
    document: { currentScript: { src: "http://localhost/js/data.js" } },
    URL,
    console,
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(source, sandbox);

const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const results = payload.cases.map(testCase =>
    sandbox.window.DollarData.getEntityUpdateStatus(
        testCase.currentData,
        testCase.entityId,
        new Date(testCase.today)
    )
);
process.stdout.write(JSON.stringify(results));
"""


@unittest.skipUnless(NODE, "Node.js is required to evaluate the frontend data module")
class TestFrontendUpdateStatus(unittest.TestCase):
    def run_status_cases(self, cases):
        payload = json.dumps({"cases": cases})
        completed = subprocess.run(
            [NODE, "-e", NODE_HARNESS, str(DATA_SCRIPT)],
            input=payload,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(
            completed.returncode,
            0,
            f"Node evaluation failed:\n{completed.stderr}",
        )

        return json.loads(completed.stdout)

    @staticmethod
    def dashboard(entity_date, captured_at, history=None):
        entity_id = "bnb"
        return {
            "entities": [
                {
                    "id": entity_id,
                    "date": entity_date,
                    "captured_at": captured_at,
                }
            ],
            "historyByEntity": {
                entity_id: history
                if history is not None
                else [
                    {
                        "date": entity_date,
                        "capturedAt": captured_at,
                    }
                ],
            },
        }

    def test_fresh_same_day_capture_is_updated(self):
        dashboard = self.dashboard(
            "2026-12-08",
            "2026-12-08T08:15:00-04:00",
        )

        [status] = self.run_status_cases([
            {
                "currentData": dashboard,
                "entityId": "bnb",
                "today": "2026-12-08T15:00:00-04:00",
            }
        ])

        self.assertTrue(status["updated"])
        self.assertEqual(status["label"], "Actualizado")
        self.assertEqual(status["referenceDate"], "2026-12-08")

    def test_carried_forward_value_is_not_updated(self):
        dashboard = self.dashboard(
            "2026-12-08",
            "2026-12-07T16:00:00-04:00",
        )

        [status] = self.run_status_cases([
            {
                "currentData": dashboard,
                "entityId": "bnb",
                "today": "2026-12-08T15:00:00-04:00",
            }
        ])

        self.assertFalse(status["updated"])
        self.assertEqual(status["label"], "No actualizado")

    def test_sunday_reuses_saturday_status(self):
        dashboard = self.dashboard(
            "2026-12-06",
            "2026-12-05T16:00:00-04:00",
            history=[
                {
                    "date": "2026-12-05",
                    "capturedAt": "2026-12-05T16:00:00-04:00",
                }
            ],
        )

        [status] = self.run_status_cases([
            {
                "currentData": dashboard,
                "entityId": "bnb",
                "today": "2026-12-06T15:00:00-04:00",
            }
        ])

        self.assertTrue(status["updated"])
        self.assertEqual(status["referenceDate"], "2026-12-05")

    def test_monday_reuses_saturday_status(self):
        dashboard = self.dashboard(
            "2026-12-07",
            "2026-12-05T16:00:00-04:00",
            history=[
                {
                    "date": "2026-12-05",
                    "capturedAt": "2026-12-05T16:00:00-04:00",
                }
            ],
        )

        [status] = self.run_status_cases([
            {
                "currentData": dashboard,
                "entityId": "bnb",
                "today": "2026-12-07T15:00:00-04:00",
            }
        ])

        self.assertTrue(status["updated"])
        self.assertEqual(status["referenceDate"], "2026-12-05")

    def test_missing_reference_day_is_not_updated(self):
        dashboard = self.dashboard(
            "2026-12-07",
            "2026-12-05T16:00:00-04:00",
            history=[],
        )

        [status] = self.run_status_cases([
            {
                "currentData": dashboard,
                "entityId": "bnb",
                "today": "2026-12-07T15:00:00-04:00",
            }
        ])

        self.assertFalse(status["updated"])
        self.assertEqual(status["label"], "No actualizado")
        self.assertEqual(status["referenceDate"], "2026-12-05")

    def test_uses_latest_capture_when_history_has_duplicates(self):
        dashboard = self.dashboard(
            "2026-12-08",
            "2026-12-08T09:00:00-04:00",
            history=[
                {
                    "date": "2026-12-08",
                    "capturedAt": "2026-12-07T16:00:00-04:00",
                },
                {
                    "date": "2026-12-08",
                    "capturedAt": "2026-12-08T09:00:00-04:00",
                },
            ],
        )

        [status] = self.run_status_cases([
            {
                "currentData": dashboard,
                "entityId": "bnb",
                "today": "2026-12-08T15:00:00-04:00",
            }
        ])

        self.assertTrue(status["updated"])
        self.assertEqual(status["label"], "Actualizado")


class TestFrontendStatusMarkup(unittest.TestCase):
    def test_modal_status_and_dimmed_rate_are_wired(self):
        index = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        script = (ROOT / "frontend" / "js" / "app.js").read_text(
            encoding="utf-8"
        )
        data = DATA_SCRIPT.read_text(encoding="utf-8")
        styles = (ROOT / "frontend" / "css" / "styles.css").read_text(
            encoding="utf-8"
        )

        self.assertIn('id="modal-entity-status"', index)
        self.assertIn("renderEntityUpdateStatus(entity);", script)
        self.assertIn("DollarData.getEntityUpdateStatus(", script)
        self.assertIn("entity-rate--dimmed", script)
        self.assertIn("getEntityUpdateStatus,", data)
        self.assertIn(
            ".entity-rate--dimmed .entity-rate__value",
            styles,
        )
        self.assertIn(".modal__status--updated", styles)
        self.assertIn(".modal__status--stale", styles)

    def test_rate_boxes_follow_selected_operation_with_animation(self):
        index = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        script = (ROOT / "frontend" / "js" / "app.js").read_text(
            encoding="utf-8"
        )
        styles = (ROOT / "frontend" / "css" / "styles.css").read_text(
            encoding="utf-8"
        )

        self.assertIn('data-operation="sell"', index)
        self.assertIn('const rateOrder = relevantRate === "buy"', script)
        self.assertIn('? ["buy", "sell"]', script)
        self.assertIn(': ["sell", "buy"]', script)
        self.assertIn("function clearRateReorderAnimations", script)
        self.assertIn("function captureRatePositions", script)
        self.assertIn("function animateRateReorder", script)
        self.assertIn("animateRateReorder(previousRatePositions);", script)
        self.assertIn("is-rate-reordering", script)
        self.assertIn(".entity-rate.is-rate-reordering", styles)
        self.assertIn(
            '.entity-rate[data-rate-type="buy"]{background',
            styles,
        )
        self.assertIn(
            '.entity-rate[data-rate-type="sell"]{background',
            styles,
        )


if __name__ == "__main__":
    unittest.main()
