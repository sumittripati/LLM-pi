from openai import AsyncOpenAI
from config import settings  # Load the project environment before constructing the client.


def create_async_client():
    return AsyncOpenAI(timeout=30, max_retries=0)
