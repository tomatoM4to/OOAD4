from textual.widgets import Label


class ChatMessage(Label):
    def __init__(self, sender: str, message: str) -> None:
        super().__init__(
            f"{sender}\n{message}",
            markup=False,
            classes="user-message" if sender == "사용자" else None,
        )
