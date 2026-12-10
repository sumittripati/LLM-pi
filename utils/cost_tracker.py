import csv
from config.settings import (BASE_DIR, INPUT_RATE, OUTPUT_RATE, USD_TO_INR)


def calculate_cost(input_tokens, output_tokens):

    input_cost = (
        input_tokens / 1_000_000
    ) * INPUT_RATE

    output_cost = (
        output_tokens / 1_000_000
    ) * OUTPUT_RATE

    total_cost_usd = input_cost + output_cost

    total_cost_inr = total_cost_usd * USD_TO_INR

    return total_cost_inr

def log_usage(operation, usage):

    if usage is None:
        print("Token usage unavailable")
        return None

    input_tokens = usage.prompt_tokens
    output_tokens = usage.completion_tokens

    cost = calculate_cost(input_tokens, output_tokens)

    csv_path = BASE_DIR / "costs.csv"

    file_is_new = (
        not csv_path.exists()
        or csv_path.stat().st_size == 0
    )

    with csv_path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if file_is_new:
            writer.writerow([
                "operation",
                "input_tokens",
                "output_tokens",
                "cost_inr"
            ])

        writer.writerow([
            operation,
            input_tokens,
            output_tokens,
            round(cost, 8)
        ])
    return cost