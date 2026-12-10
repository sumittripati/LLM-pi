import os
import sys
import argparse
from conversation import ConversationManager
from services.classification import classify_with_validation
from config.settings import MAX_CALLS_PER_RUN
from utils.call_budget import CallBudget
from services.reply import stream_reply
from config.openai_client import create_client
from utils.prompt_loader import load_prompt
from utils.validators import validate_message
from utils.cost_tracker import log_usage

from openai import (
    AuthenticationError,
    RateLimitError,
    APITimeoutError,
    APIConnectionError,
    BadRequestError,
    APIStatusError
)

client = create_client()
conversation_manager = ConversationManager()

try:
    customer_id = input("Enter Customer ID: ").strip()
    if not customer_id:
        raise ValueError("Customer ID cannot be empty")

    # 1. Customer input
    user_input = input("Enter customer message: ")
    customer_message = validate_message(user_input)

    # Load previous conversation
    history = conversation_manager.get_history(customer_id)
    print("Previous Turns:",conversation_manager.count_turns(customer_id))
          
    # 2. Load system prompt
    system_prompt = load_prompt("v1")

    # 3. Initialize API budget
    budget = CallBudget(MAX_CALLS_PER_RUN)

    # 4. Classification with validation
    response = classify_with_validation(
        system_prompt,
        customer_message,
        budget,
        history=history
    )

    # 5. Display validated result
    print("\n--- VALIDATED JSON ---")
    print(response.model_dump_json(indent=2))

    category = response.category

    print("\n--- CLASSIFICATION RESULT ---")
    print("Category:", category)
    print("Urgency:", response.urgency)
    print("Order ID:", response.entities.order_id)
    print("Product:", response.entities.product)
    print("Confidence:", response.confidence)

    # 6. Check spam
    if category == "spam":
        print("\nSpam detected. Reply skipped.")

    # 7. Check remaining budget
    elif budget.remaining <= 0:
        print("\nNo API calls remaining for reply.")

    # 8. Generate streaming reply
    else:
        print("\n--- SUGGESTED REPLY (DRAFT) ---")

        try:
            reply, usage, finish_reason = stream_reply(
                client,
                customer_message,
                category,
                budget,
                history=history
            )

            print()

            # Record reply cost
            reply_cost = log_usage("reply_stream", usage)

            # Validate reply
            if finish_reason != "stop":
                raise ValueError("Reply is incomplete")

            if not reply:
                raise ValueError("Reply is empty")

            conversation_manager.add_turn(customer_id,customer_message,reply)
            print("Conversation saved successfully.")

            if reply_cost is not None:
                print(f"\nReply Cost: INR {reply_cost:.6f}")

            print("Reply requires human review.")

        except Exception:
            print("\nWARNING: Reply may be incomplete. Do not use it.")
            raise

    # 9. Display API budget
    print("\n--- API BUDGET ---")
    print("API Attempts:", budget.calls)
    print("Remaining Calls:", budget.remaining)


except AuthenticationError:
    print("Invalid API key")

except RateLimitError:
    print("API rate limit or quota exceeded")

except APITimeoutError:
    print("API request timed out")

except APIConnectionError:
    print("Unable to connect to OpenAI API")

except BadRequestError:
    print("Invalid API request")

except APIStatusError as error:
    print("API Error:", error.status_code)

except (ValueError, FileNotFoundError) as error:
    print("Error:", error)

except RuntimeError as error:
    print("Runtime Error:", error)

except Exception as error:
    print("Unexpected Error:", type(error).__name__)