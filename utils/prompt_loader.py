from config.settings import BASE_DIR


def load_prompt(version):
    return load_prompt_file(f"prompt_{version}.txt")


def load_prompt_file(filename):
    path = BASE_DIR / "prompts" / filename
    prompt = path.read_text(encoding="utf-8").strip()
    if not prompt:
        raise ValueError(f"Prompt file is empty: {filename}")
    return prompt
