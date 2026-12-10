from config.openai_client import create_client
from config.settings import MODEL_NAME

client = create_client()

parts = []

with client.chat.completions.create(
    model=MODEL_NAME,
    messages=[
        {
            "role": "user",
            "content": "Explain JavaScript closures in simple words."
        }
    ],
    stream=True

) as stream:

    for chunk in stream:

        if not chunk.choices:
            continue

        content = chunk.choices[0].delta.content

        if content:

            print(content, end="", flush=True)

            parts.append(content)

reply = "".join(parts).strip()

print("\n\nComplete Reply:")
print(reply)