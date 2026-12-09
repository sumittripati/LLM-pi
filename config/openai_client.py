import os
from openai import OpenAI
from config import settings


def create_client():

    api_key = os.getenv("OPENAI_API_KEY")

    if not api_key:
        raise ValueError("OPENAI_API_KEY is missing")

    client = OpenAI(
        api_key=api_key,
        timeout=30.0,
        max_retries=0
    )

    return client