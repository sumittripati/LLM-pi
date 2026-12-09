import os
from openai import OpenAI
from services.classification import classify_message
from config.settings import (MODEL_NAME, TEMPERATURE, ALLOWED_CATEGORIES)
from config.openai_client import create_client
from utils.prompt_loader import load_prompt
from utils.validators import (validate_response, validate_message)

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

client = create_client()

customer_message = input("Enter customer message: ")
customer_message = validate_message(customer_message)

# New: System prompt
system_prompt = load_prompt("v1")

response = classify_message(customer_message, system_prompt)

result = response.choices[0].message.content
try:
    category, reason = validate_response(result)
    print("\nClassification Result:")
    print("Category:", category)
    print("Reason:", reason)

except ValueError as error:
    print("Validation Error:", error)