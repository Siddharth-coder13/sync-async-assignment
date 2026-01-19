"""Simple callback server for testing async requests."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import uvicorn
from datetime import datetime
from load_tester.metrics import MetricsCollector
import time

app = FastAPI(title="Test Callback Server")
# metrics_collector = MetricsCollector()

received_callbacks = []


@app.post("/callback")
async def receive_callback(request: Request):
    """Receive callback from async requests."""
    try:
        payload = await request.json()
        callback_data = {
            "received_at": time.perf_counter(),
            "payload": payload,
            "request_id": payload.get("request_id")
        }
        received_callbacks.append(callback_data)
        print("CALLBACK request_id:", payload.get("request_id"))
        # metrics_collector.record_callback_delivery(payload.get("request_id"))
        # print(f"Received callback: {payload}")
        return JSONResponse(content={"status": "received", "data": callback_data})
    except Exception as e:
        print(f"Error receiving callback: {e}")
        return JSONResponse(
            content={"status": "error", "error": str(e)},
            status_code=500
        )


@app.get("/callbacks")
async def list_callbacks():
    """List all received callbacks."""
    return {"count": len(received_callbacks), "callbacks": received_callbacks}

@app.get("/metrics")
async def metrics():
    return {
        "count": len(received_callbacks),
        "callbacks": received_callbacks,
    }

@app.delete("/callbacks")
async def clear_callbacks():
    """Clear all received callbacks."""
    global received_callbacks
    received_callbacks = []
    return {"status": "cleared"}


if __name__ == "__main__":
    print("Starting test callback server on http://localhost:8001")
    print("Callback endpoint: http://localhost:8001/callback")
    uvicorn.run(app, host="0.0.0.0", port=8001)
