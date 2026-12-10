import json
from config.settings import BASE_DIR
from pydantic import ValidationError

from schemas import TriageResult
from json_utils import parse_json
from config.settings import BASE_DIR
from utils.cost_tracker import record_usage
import time
from config.settings import MODEL_NAME, TEMPERATURE
from config.openai_client import create_client
from openai import (APITimeoutError, APIConnectionError)

class ClassificationError(Exception):
    pass
def classify_message(system_prompt, customer_message, budget, history):
    budget.consume()
    client = create_client()
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {
                "role": "system",
                "content": system_prompt
            },
            *(history or []),
            {
                "role": "user",
                "content": customer_message
            }
        ],
        temperature=TEMPERATURE
    )

    return response


# vailidate output 
def validate_output(raw_response: str) -> TriageResult:
    data = parse_json(raw_response)
    validated_result = TriageResult.model_validate(data)
    return validated_result



# 2. Retry temporary network failures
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

# 3. Extract raw model response
def extract_text(response) -> str:
    if not response.choices:
        raise ValueError("No response choices")

    choice = response.choices[0]

    if choice.finish_reason != "stop":
        raise ValueError(
            f"Incomplete response: {choice.finish_reason}"
        )

    raw_text = choice.message.content

    if not raw_text or not raw_text.strip():
        raise ValueError("Empty model response")

    return raw_text

# 4. Validate JSON using Pydantic
def validate_output(raw_response: str) -> TriageResult:

    data = parse_json(raw_response)

    result = TriageResult.model_validate(data)

    return result


def repair_response(client, customer_message, raw_text, validation_error, budget):
    repair_prompt = (BASE_DIR / "prompts" / "repair.txt").read_text(encoding="utf-8")

    repair_data = {
        "customer_message": customer_message,
        "invalid_response": raw_text,
        "validation_error": str(validation_error),
        "required_schema": TriageResult.model_json_schema()
    }

    response = classify_message(
        client,
        repair_prompt,
        json.dumps(repair_data, ensure_ascii=False),
        budget
    )

    return response


def classify_with_validation(
    system_prompt,
    customer_message,
    budget,
    history=None
) -> TriageResult:

    # First API request
    response = call_with_retry(
        system_prompt,
        customer_message,
        budget,
        history=None
    )

    # Record first request cost
    record_usage("classification", response)

    raw_text = ""

    # First validation
    try:
        raw_text = extract_text(response)

        result = validate_output(raw_text)

        return result

    except ValueError as error:
        print("\nModel output validation failed")

        validation_error = str(error)

    # Check budget before repair
    if budget.remaining <= 0:
        raise ClassificationError(
            "No API budget remaining for repair"
        )

    print("\nAttempting one repair...")

    # Second API request
    repaired_response = repair_response(
        customer_message,
        raw_text,
        validation_error,
        budget
    )

    # Record repair cost
    record_usage("repair", repaired_response)

    # Final validation
    try:
        repaired_text = extract_text(
            repaired_response
        )

        result = validate_output(repaired_text)

        return result

    except ValueError as error:
        raise ClassificationError(
            "Classification failed after one repair"
        ) from error
