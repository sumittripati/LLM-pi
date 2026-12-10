import time
from config.settings import MODEL_NAME, TEMPERATURE
from config.openai_client import create_client
from openai import (APITimeoutError, APIConnectionError)
def classify_message(system_prompt, customer_message, budget):
    budget.consume()
    client = create_client()
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": customer_message
            }
        ],
        temperature=TEMPERATURE
    )

    return response

def call_with_retry(system_prompt, customer_message, budget, max_attempts=2):
    for attempt in range(1, max_attempts + 1):
        try:
            print(f"API Attempt: {attempt}")
            return classify_message(system_prompt, customer_message, budget)
        except (APITimeoutError, APIConnectionError):
            if (attempt == max_attempts or budget.remaining == 0):
                raise
            print("Temporary API failure. Retrying...")
            time.sleep(1)