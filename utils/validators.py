from config.settings import ALLOWED_CATEGORIES


def validate_response(result):

    if not result:
        raise ValueError("Empty AI response")

    lines = result.strip().splitlines()

    if len(lines) != 2:
        raise ValueError("Expected exactly two lines")

    if not lines[0].startswith("Category:"):
        raise ValueError("Category field is missing")

    if not lines[1].startswith("Reason:"):
        raise ValueError("Reason field is missing")

    category = lines[0].split(":", 1)[1].strip()

    reason = lines[1].split(":", 1)[1].strip()

    if category not in ALLOWED_CATEGORIES:
        raise ValueError("Invalid category")

    if not reason:
        raise ValueError("Reason cannot be empty")

    return category, reason

def validate_message(message):

    message = message.strip()

    if not message:
        raise ValueError("Customer message cannot be empty")

    return message