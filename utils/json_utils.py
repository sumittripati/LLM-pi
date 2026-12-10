
import json


def clean_json(raw_text: str) -> str:
    """
    Remove surrounding markdown code fences.
    """

    text = raw_text.strip()

    lines = text.splitlines()

    if (
        len(lines) >= 2
        and lines[0].strip().lower() in {"```json", "```"}
        and lines[-1].strip() == "```"
    ):
        text = "\n".join(lines[1:-1]).strip()

    return text


def parse_json(raw_text: str) -> dict:
    """
    Convert cleaned JSON text into a Python dictionary.
    """

    cleaned_text = clean_json(raw_text)

    data = json.loads(cleaned_text)

    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")

    return data
