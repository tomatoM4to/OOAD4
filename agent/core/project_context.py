from dataclasses import dataclass, field
from pathlib import Path

from agent.data_types import Message


@dataclass
class ProjectContext:
    _rootPath: Path
    _instructions: str
    _messages: list[Message] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        self.append(Message("system", self._instructions))

    def append(self, message: Message) -> None:
        self._messages.append(message)

    def get_messages(self) -> list[Message]:
        return self._messages.copy()
