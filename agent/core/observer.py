from dataclasses import dataclass
from typing import Protocol

from agent.data_types import EventType


@dataclass
class AgentEvent:
    type: EventType
    message: str


class AgentObserver(Protocol):
    def on_event(self, event: AgentEvent) -> None: ...
