import os
from openai import OpenAI
from services.classification import classify_message
from config.settings import (MODEL_NAME, TEMPERATURE, ALLOWED_CATEGORIES)
from config.openai_client import create_client
from utils.prompt_loader import load_prompt
from utils.validators import (validate_response, validate_message)
from utils.cost_tracker import (calculate_cost, log_usage)

client = create_client()

user_input = input("Enter customer message: ")
customer_message = validate_message(user_input)

# New: System prompt
system_prompt = load_prompt("v1")

response = classify_message(system_prompt, customer_message)

result = response.choices[0].message.content

usage = response.usage

cost = log_usage("classification", usage)

if usage is not None:

    input_tokens = usage.prompt_tokens
    output_tokens = usage.completion_tokens
    total_tokens = usage.total_tokens

     # NEW: Calculate cost
    cost = calculate_cost(input_tokens, output_tokens)

    print("\n--- TOKEN USAGE ---")
    print("Input Tokens:", input_tokens)
    print("Output Tokens:", output_tokens)
    print("Total Tokens:", total_tokens)
    print(f"Estimated Cost: INR {cost:.6f}")
else:
    print("Token usage unavailable")

try:
    category, reason = validate_response(result)
    print("\nClassification Result:")
    print("Category:", category)
    print("Reason:", reason)

except ValueError as error:
    print("Validation Error:", error)