from config.settings import BASE_DIR


def load_prompt(version):

    prompt_path = BASE_DIR / "prompts" / f"prompt_{version}.txt"

    if not prompt_path.exists():
        raise FileNotFoundError("Prompt file not found")

    prompt = prompt_path.read_text(encoding="utf-8").strip()

    if not prompt:
        raise ValueError("Prompt file is empty")

    return prompt