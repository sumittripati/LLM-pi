"""P1 service entry point for the Triage v1 classifier."""

from services.classifier import Classifier, validate_output
from config.openai_client import create_client
from services.model_router import select_model
from utils.cost_tracker import CostLogger


def classify_with_validation(system_prompt, customer_message, budget, history=None):
    history = history or []
    classifier = Classifier(create_client, system_prompt=system_prompt)
    model = select_model(customer_message, history)
    result, _ = classifier.classify(customer_message, history, "", model, budget, CostLogger())
    return result
