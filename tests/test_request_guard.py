import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from api import app
from api_schemas import ClassifyResponse
from utils.rate_limiter import RateLimiter


class GuardAndStream(unittest.TestCase):
    def test_limits_and_headers(self):
        with TestClient(app) as http:
            app.state.rate_limiter = RateLimiter(2, 60)
            origin = {"Origin": "http://localhost:3000"}
            response = http.post("/classify", content=b"x" * 262145, headers=origin)
            self.assertEqual(response.status_code, 413)
            self.assertEqual(response.headers["access-control-allow-origin"], origin["Origin"])
            self.assertEqual(response.headers["x-request-id"], response.json()["error"]["request_id"])
            self.assertEqual(http.post("/batch", content=b"").status_code, 400)
            limited = http.post("/classify/stream", json={"message": "hello"})
            self.assertEqual(limited.status_code, 429)
            self.assertGreater(int(limited.headers["retry-after"]), 0)
            self.assertEqual(http.get("/health").status_code, 200)

    def test_stream_and_free_replay(self):
        fixture = ClassifyResponse(category="question", urgency="normal",
            entities={"order_id":None, "product":None}, confidence=.9, suggested_reply="Initial",
            model_name="gpt-4o-mini", cost_inr=.01, latency_seconds=.1,
            input_tokens=10, output_tokens=5, total_tokens=15)
        async def chunks():
            yield NS(choices=[NS(delta=NS(content="Final reply"), finish_reason="stop")],
                     usage=NS(prompt_tokens=2, completion_tokens=3,total_tokens=5))
        class Stream:
            def __aiter__(self): return chunks()
            async def close(self): pass
        create = AsyncMock(return_value=Stream())
        cache = MagicMock()
        cache.get.return_value = None
        with TestClient(app) as http, patch("services.streaming.classify_message", new=AsyncMock(return_value=fixture)), patch("services.streaming.ResponseCache", return_value=cache), patch("services.streaming.CostLogger") as logger:
            app.state.client = NS(chat=NS(completions=NS(create=create)),close=AsyncMock())
            logger.return_value.record.return_value = .02
            def events():
                r = http.post("/classify/stream", json={"message":"Hello"})
                return [json.loads(line) for line in r.text.splitlines()]
            first = events()
            self.assertEqual([event["type"] for event in first], ["classification","delta","done"])
            self.assertEqual(first[-1]["result"]["cost_inr"], .03)
            cache.get.return_value = cache.set.call_args.args[1]
            second = events()
            self.assertEqual(second[-1]["result"]["cost_inr"], 0)
            self.assertEqual(second[1]["text"], "Final reply")
            create.assert_awaited_once()
