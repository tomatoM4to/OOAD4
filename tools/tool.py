from abc import ABC, abstractmethod
from copy import deepcopy
from typing import final

from agent.data_types import ToolCall, ToolResult
from tools.security_manager import SecurityManager


class Tool(ABC):
    def __init__(self, security: SecurityManager, schemas: list[dict]) -> None:
        self._security = security
        self._schemas = schemas

    def get_schemas(self) -> list[dict]:
        return deepcopy(self._schemas)

    @final
    def execute(self, call: ToolCall) -> ToolResult:
        decision = self._security.check(call)
        if not decision.allowed:
            return ToolResult(call.id, False, decision.reason)
        return self._perform(call)

    @abstractmethod
    def _perform(self, call: ToolCall) -> ToolResult: ...
