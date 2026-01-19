"""Results reporting."""
import json
from typing import Dict, Any
from datetime import datetime
import csv

from .metrics import MetricsCollector


class Reporter:
    """Reports load test results."""

    def __init__(self, metrics: MetricsCollector):
        self.metrics = metrics

    # ------------------------
    # Core report generation
    # ------------------------

    def generate_report(self) -> Dict[str, Any]:
        summary = self.metrics.get_summary()

        return {
            "timestamp": datetime.utcnow().isoformat(),
            "sync": summary.get("sync", {}),
            "async": summary.get("async", {}),
        }

    # ------------------------
    # Console output
    # ------------------------

    def print_report(self):
        report = self.generate_report()

        print("\n" + "=" * 80)
        print("LOAD TEST REPORT")
        print("=" * 80)
        print(f"Timestamp: {report['timestamp']}")

        self._print_section("SYNC REQUESTS", report["sync"], unit="ms")
        self._print_section("ASYNC REQUESTS (enqueue → callback)", report["async"], unit="ms")

        print("=" * 80 + "\n")

    def _print_section(self, title: str, metrics: Dict[str, Any], unit: str):
        print(f"\n--- {title} ---")

        count = metrics.get("count", 0)
        print(f"Total Requests: {count}")

        if count == 0:
            print("No data collected.")
            return

        scale = 1000 if unit == "ms" else 1

        for key in ["min", "p50", "p95", "p99", "p99.9", "max", "mean", "median"]:
            if key in metrics:
                value = metrics[key] * scale
                print(f"{key:>6}: {value:.2f} {unit}")

    # ------------------------
    # Export formats
    # ------------------------

    def export_json(self, filepath: str):
        report = self.generate_report()
        with open(filepath, "w") as f:
            json.dump(report, f, indent=2)
        print(f"Report exported to {filepath}")

    def export_csv(self, filepath: str):
        report = self.generate_report()

        with open(filepath, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["category", "metric", "value"])

            for category in ("sync", "async"):
                metrics = report.get(category, {})
                for key, value in metrics.items():
                    writer.writerow([category, key, value])

        print(f"CSV exported to {filepath}")
