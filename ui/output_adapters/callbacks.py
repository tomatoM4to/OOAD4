from __future__ import annotations

from dataclasses import dataclass
from logging import Logger
from typing import TYPE_CHECKING

from agent.core.observer import AgentEvent, AgentObserver

if TYPE_CHECKING:
    from ui.output_adapters.chat_interface import ChatInterface


@dataclass(frozen=True)
class TuiCallback(AgentObserver):
    _app: ChatInterface

    def on_event(self, event: AgentEvent) -> None:
        self._app.call_from_thread(self._app.render_event, event)


@dataclass
class FileLogCallback(AgentObserver):
    _logger: Logger

    def on_event(self, event: AgentEvent) -> None:
        self._logger.info("Agent event %s", event.type.name)
