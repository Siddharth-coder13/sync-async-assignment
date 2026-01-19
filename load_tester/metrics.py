"""Metrics collection."""
import time
from typing import List, Dict, Any
from statistics import mean, median
from threading import Lock
import numpy as np


class MetricsCollector:
    """Collects and calculates performance metrics."""

    def __init__(self):
        self._lock = Lock()

        # Sync request metrics
        self.sync_latencies: List[float] = []

        # Async request metrics (enqueue → callback)
        self.async_latencies: List[float] = []

        # Tracking maps
        self.request_start_times: Dict[str, float] = {}
        self.callback_times: Dict[str, float] = {}

    # ------------------------
    # Recording methods
    # ------------------------

    def record_sync_latency(self, latency: float):
        """Record synchronous request latency."""
        with self._lock:
            self.sync_latencies.append(latency)

    def record_async_start(self, request_id: str):
        """Record async request enqueue time."""
        with self._lock:
            self.request_start_times[request_id] = time.perf_counter()

    def record_callback_delivery(self, request_id: str):
        """Record callback delivery time."""
        with self._lock:
            start_time = self.request_start_times.get(request_id)
            if start_time is None:
                return

            end_time = time.perf_counter()
            latency = end_time - start_time

            self.async_latencies.append(latency)
            self.callback_times[request_id] = end_time


    def record_callback_time(self, request_id: str, callback_time: float):
        """
        Record callback arrival time.
        Called by the load tester AFTER fetching callbacks from callback server.
        """
        with self._lock:
            self.callback_times[request_id] = callback_time

    def finalize_async_metrics(self):
        """
        Correlate async request start times with callback times
        and compute end-to-end async latencies.
        """
        with self._lock:
            self.async_latencies.clear()

            for request_id, start_time in self.request_start_times.items():
                callback_time = self.callback_times.get(request_id)
                if callback_time is None:
                    continue  # missing callback

                latency = callback_time - start_time
                if latency >= 0:
                    self.async_latencies.append(latency)

    def get_async_start_count(self) -> int:
        """Get number of async requests started."""
        with self._lock:
            return len(self.request_start_times)

    def get_async_callback_count(self) -> int:
        """Get number of async requests completed."""
        with self._lock:
            return len(self.callback_times)

    # ------------------------
    # Calculation helpers
    # ------------------------

    def _calculate_percentiles(self, values: List[float]) -> Dict[str, float]:
        if not values:
            return {
                "count": 0,
                "min": 0.0,
                "max": 0.0,
                "mean": 0.0,
                "median": 0.0,
                "p50": 0.0,
                "p95": 0.0,
                "p99": 0.0,
                "p99.9": 0.0,
            }

        sorted_values = sorted(values)
        print(sorted_values)
        return {
            "count": len(sorted_values),
            "min": min(sorted_values),
            "max": max(sorted_values),
            "mean": mean(sorted_values),
            "median": median(sorted_values),
            "p50": np.percentile(sorted_values, 50),
            "p95": np.percentile(sorted_values, 95),
            "p99": np.percentile(sorted_values, 99),
            "p99.9": np.percentile(sorted_values, 99.9),
        }

    # ------------------------
    # Public reporting API
    # ------------------------

    def get_sync_metrics(self) -> Dict[str, Any]:
        """Get synchronous request metrics."""
        with self._lock:
            return self._calculate_percentiles(self.sync_latencies)

    def get_async_metrics(self) -> Dict[str, Any]:
        """Get async end-to-end metrics (enqueue → callback)."""
        with self._lock:
            return self._calculate_percentiles(self.async_latencies)

    def get_summary(self) -> Dict[str, Any]:
        """Get summary of all collected metrics."""
        return {
            "sync": self.get_sync_metrics(),
            "async": self.get_async_metrics(),
        }

    def reset(self):
        """Reset all metrics."""
        with self._lock:
            self.sync_latencies.clear()
            self.async_latencies.clear()
            self.request_start_times.clear()
            self.callback_times.clear()
