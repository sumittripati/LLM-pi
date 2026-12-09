from config.settings import MODEL_NAME, TEMPERATURE
from config.openai_client import create_client

def classify_message(system_prompt, customer_message):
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