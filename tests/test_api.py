import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from benchmark import Fixture
from evaluate import evaluation_directory
from server import app
from services.async_classification import classify_message


class Routes(unittest.TestCase):
    def test_routes(self):
        with evaluation_directory() as root, patch("server.create_async_client", return_value=Fixture()), TestClient(app) as http:
            app.state.client = Fixture()
            async def isolated(**kwargs):
                return await classify_message(**kwargs, directory=root, cache_enabled=True)
            with patch("server.classify_message", isolated), patch("services.async_classification.classify_message", isolated):
                self.assertEqual(http.get("/health").status_code, 200)
                for route, payload, status in [
                    ("classify", {"message": " "}, 400), ("classify", {"message": "x"*4001}, 413),
                    ("batch", {"messages": []}, 400), ("batch", {"messages": ["x"]*11}, 413),
                ]:
                    self.assertEqual(http.post("/"+route, json=payload).status_code, status)
                request = {"message":"Where is order 4471?", "customer_id":"test"}
                self.assertEqual(http.post("/classify", json=request).status_code, 200)
                replay = http.post("/classify", json=request).json()
                self.assertTrue(replay["cache_hit"])
                self.assertEqual(replay["cost_inr"], 0)
                batch = http.post("/batch", json={"messages":["hello", "urgent refund"]}).json()
                self.assertEqual(batch["successful"], 2)
                self.assertEqual([r["index"] for r in batch["results"]], [0, 1])
