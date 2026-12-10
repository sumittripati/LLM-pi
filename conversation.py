
import json
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_PATH = (BASE_DIR / "data" / "conversations.json")

class ConversationManager:

    def __init__(self, file_path=None):

        self.file_path = (
            Path(file_path)
            if file_path is not None
            else DEFAULT_PATH
        )

        self.file_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.conversations = self.load()


    def load(self) -> dict:

        if not self.file_path.exists():
            return {}

        with self.file_path.open(
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        if not isinstance(data, dict):
            raise ValueError(
                "Invalid conversation storage"
            )

        for customer_id, history in data.items():

            if not isinstance(history, list):
                raise ValueError(
                    "Invalid customer history"
                )

            if len(history) % 2 != 0:
                raise ValueError(
                    "Incomplete conversation turn"
                )

            for index, message in enumerate(history):

                expected_role = (
                    "user"
                    if index % 2 == 0
                    else "assistant"
                )

                if (
                    not isinstance(message, dict)
                    or message.get("role") != expected_role
                    or not isinstance(
                        message.get("content"), str
                    )
                ):
                    raise ValueError(
                        "Invalid conversation message"
                    )

        return data


    def save(self) -> None:

        temporary_path = self.file_path.with_suffix(
            ".tmp"
        )

        with temporary_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                self.conversations,
                file,
                indent=2,
                ensure_ascii=False
            )

        temporary_path.replace(self.file_path)


    def get_history(
        self,
        customer_id: str
    ) -> list:

        history = self.conversations.get(
            customer_id,
            []
        )

        return [
            message.copy()
            for message in history
        ]


    def add_turn(
        self,
        customer_id: str,
        user_message: str,
        assistant_response: str
    ) -> None:

        if not customer_id.strip():
            raise ValueError(
                "Customer ID cannot be empty"
            )

        if not user_message.strip():
            raise ValueError(
                "User message cannot be empty"
            )

        if not assistant_response.strip():
            raise ValueError(
                "Assistant response cannot be empty"
            )

        if customer_id not in self.conversations:

            self.conversations[customer_id] = []

        self.conversations[customer_id].extend([
            {
                "role": "user",
                "content": user_message
            },
            {
                "role": "assistant",
                "content": assistant_response
            }
        ])

        self.save()


    def clear_history(
        self,
        customer_id: str
    ) -> None:

        self.conversations.pop(
            customer_id,
            None
        )

        self.save()


    def count_turns(
        self,
        customer_id: str
    ) -> int:

        history = self.get_history(customer_id)

        return len(history) // 2
