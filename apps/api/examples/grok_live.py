"""Explicit, single-call verification against xAI using the in-process demo."""

import httpx

from examples.grok_citations import run_demo
from examples.grok_offline import OFFLINE_PROVIDER_ID, fixture_api

XAI_CHAT_URL = "https://api.x.ai/v1/chat/completions"


class OneShotXAITransport(httpx.AsyncBaseTransport):
    """Permit only one POST to the documented xAI chat endpoint."""

    def __init__(self, upstream: httpx.AsyncBaseTransport):
        self.upstream = upstream
        self.attempted = False
        self.served_model: str | None = None

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.method != "POST" or str(request.url) != XAI_CHAT_URL:
            raise ValueError("The live demo only permits the official xAI chat endpoint.")
        if self.attempted:
            raise ValueError("The live demo permits only one provider request.")
        self.attempted = True
        response = await self.upstream.handle_async_request(request)
        if response.is_success:
            await response.aread()
            body = response.json()
            model = body.get("model") if isinstance(body, dict) else None
            if isinstance(model, str) and model.startswith("grok-"):
                self.served_model = model
        return response

    async def aclose(self):
        await self.upstream.aclose()


def run_live(credential: str, model: str, case: str) -> dict:
    transport = OneShotXAITransport(httpx.AsyncHTTPTransport(retries=0, trust_env=False))
    with fixture_api(transport, credential, "xAI") as api:
        result = run_demo(api, OFFLINE_PROVIDER_ID, model, case)
    if not transport.served_model:
        raise ValueError("The xAI response did not identify a Grok model.")
    return {"mode": "live_xai", "served_model": transport.served_model, **result}
