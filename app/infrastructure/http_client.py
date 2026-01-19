"""HTTP client for callback delivery."""
import httpx
from typing import Dict, Any, Optional

from app.config import settings


class HTTPClient:
    """HTTP client for making callback requests."""
    
    def __init__(self, timeout: int = None):
        self.timeout = timeout or settings.callback_timeout
        self.client = httpx.Client(timeout=self.timeout)
    
    def post_callback(
        self,
        url: str,
        payload: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None
    ) -> httpx.Response:
        """
        POST callback to the specified URL.
        
        Args:
            url: Callback URL
            payload: JSON payload to send
            headers: Optional headers
            
        Returns:
            HTTP response
            
        Raises:
            httpx.HTTPError: If request fails
        """
        response = self.client.post(
            url,
            json=payload,
            headers=headers or {}
        )
        response.raise_for_status()
        return response
    
    def close(self):
        """Close the HTTP client."""
        self.client.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# Global HTTP client instance
http_client = HTTPClient()
