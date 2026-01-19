"""Load generation logic."""
import asyncio
import time
import httpx
from typing import Optional
import uuid
import logging
from .metrics import MetricsCollector
from .reporter import Reporter


class LoadGenerator:
    """Generates load for testing."""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.metrics = MetricsCollector()
        self.logger = logging.getLogger(__name__)

    # ------------------------
    # Internal helpers
    # ------------------------

    async def _send_sync_request(self, client: httpx.AsyncClient, data: dict):
        start_time = time.perf_counter()
        try:
            response = await client.post(
                f"{self.base_url}/sync/",
                json={"data": data},
            )
            response.raise_for_status()
            latency = time.perf_counter() - start_time
            self.metrics.record_sync_latency(latency)
        except Exception as e:
            print(f"Sync request failed: {e}")
            # traceback.print_exc()

    async def _send_async_request(
        self,
        client: httpx.AsyncClient,
        callback_url: str,
        data: dict,
    ):

        request_id = str(uuid.uuid4())
        self.metrics.record_async_start(request_id)
        try:
            response = await client.post(
                f"{self.base_url}/async/",
                json={
                    "callback_url": callback_url,
                    "data": data,
                    "request_id": request_id,
                },
            )
            response.raise_for_status()
            result = response.json()
            request_id = result.get("request_id")

        except Exception as e:
            print(f"Async request failed: {e}")
            # traceback.print_exc()

    # ------------------------
    # Public API
    # ------------------------

    async def generate_sync_load(
        self,
        requests_per_second: int,
        duration_seconds: int,
        data: Optional[dict] = None,
        concurrency: int = 50,
    ):
        """
        Generate synchronous request load (true concurrency).
        """

        self.logger.info("Starting sync load test")

        data = data or {}
        interval = 1.0 / requests_per_second
        end_time = time.monotonic() + duration_seconds

        semaphore = asyncio.Semaphore(concurrency)

        async with httpx.AsyncClient(timeout=30.0) as client:

            async def worker():
                async with semaphore:
                    await self._send_sync_request(client, data)

            while time.monotonic() < end_time:
                asyncio.create_task(worker())
                await asyncio.sleep(interval)

    async def generate_async_load(
        self,
        requests_per_second: int,
        duration_seconds: int,
        callback_url: str,
        data: Optional[dict] = None,
        concurrency: int = 50,
    ):
        """
        Generate asynchronous request load (true concurrency).
        """

        self.logger.info("Starting async load test")

        data = data or {}
        interval = 1.0 / requests_per_second
        end_time = time.monotonic() + duration_seconds

        semaphore = asyncio.Semaphore(concurrency)
        tasks: list[asyncio.Task] = []

        async with httpx.AsyncClient(timeout=30.0) as client:

            async def worker():
                async with semaphore:
                    await self._send_async_request(
                        client,
                        callback_url,
                        data,
                    )

            while time.monotonic() < end_time:
                tasks.append(asyncio.create_task(worker()))
                await asyncio.sleep(interval)

        await asyncio.gather(*tasks, return_exceptions=True)

    async def fetch_callback_metrics(
        self,
        callback_server_url: str,
        timeout: float = 5.0,
    ) -> Optional[dict]:
        """
        Fetch async callback metrics from the callback server.

        This is intentionally done via HTTP because the callback server
        runs in a separate process and owns callback timing metrics.
        """
        metrics_url = f"{callback_server_url.rstrip('/')}/metrics"

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(metrics_url)
                resp.raise_for_status()
                return resp.json()
        except Exception as exc:
            # Do NOT fail the load test if metrics are unavailable
            self.logger.warning(
                "Failed to fetch callback metrics: %s", exc
            )
            return None


    async def handle_callbacks(self, callback_url):
        callback_metrics = await self.fetch_callback_metrics(
            callback_server_url=callback_url
        )

        for callback in callback_metrics.get("callbacks", []):
            self.metrics.record_callback_time(callback.get("request_id"), callback.get("received_at"))
        
        self.metrics.finalize_async_metrics()

    def get_metrics(self):
        return self.metrics.get_summary()

    def reset_metrics(self):
        self.metrics.reset()


# ------------------------
# Entry point
# ------------------------

async def main():

    generator = LoadGenerator()
    
    # Generate sync load
    await generator.generate_sync_load(
        requests_per_second=50,
        duration_seconds=60,
        concurrency=100
    )

    # Generate async load
    await generator.generate_async_load(
        requests_per_second=50,
        duration_seconds=60,
        callback_url="http://localhost:8001/callback",
        concurrency=100,
    )

    await asyncio.sleep(10)

    # await generator.handle_callbacks("http://localhost:8001")
    callback_metrics = await generator.fetch_callback_metrics(
        callback_server_url="http://localhost:8001/"
    )

    for callback in callback_metrics.get("callbacks", []):
        generator.metrics.record_callback_time(callback.get("request_id"), callback.get("received_at"))
    
    generator.metrics.finalize_async_metrics()
    
    # Generate reports
    reporter = Reporter(generator.metrics)
    reporter.export_json("report_async.json")
    reporter.export_csv("report_async.csv")


if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    asyncio.run(main())
