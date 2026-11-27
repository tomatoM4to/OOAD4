from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING

from agent.core.llm_client import LLMClient
from agent.core.observer import AgentEvent, AgentObserver
from agent.core.project_context import ProjectContext
from agent.data_types import EventType, Message, TaskResult, TaskStatus

if TYPE_CHECKING:
    from tools.tool_manager import ToolManager


class AgentExecutor:
    def __init__(
        self, context: ProjectContext, llm: LLMClient, toolManager: ToolManager,
        maxIterations: int,
    ) -> None:
        self._context = context
        self._llm = llm
        self._toolManager = toolManager
        self._observers: list[AgentObserver] = []
        self._maxIterations = maxIterations
        self._stopRequested = Event()
        self._status = TaskStatus.IDLE

    def run(self, prompt: str) -> TaskResult:
        self._stopRequested.clear()
        self._build_context()
        self._context.append(Message("user", prompt))
        changedFiles: list[Path] = []
        self._status = TaskStatus.RUNNING
        self._notify_observers(AgentEvent(EventType.TASK_STARTED, "Task started"))

        try:
            schemas = self._toolManager.get_schemas()
            for _ in range(self._maxIterations):
                if self._stopRequested.is_set():
                    break
                self._notify_observers(AgentEvent(EventType.LLM_REQUEST, "Requesting completion"))
                if self._stopRequested.is_set():
                    break
                response = self._llm.chat(self._context.get_messages(), schemas)
                message = response.message
                self._context.append(message)
                if self._stopRequested.is_set():
                    break
                if response.finishReason == "stop" and not message.toolCalls and message.content:
                    self._status = TaskStatus.COMPLETED
                    summary = message.content
                    break
                if response.finishReason != "tool_calls" or not message.toolCalls:
                    self._status = TaskStatus.ERROR
                    summary = f"Unexpected completion (finish_reason={response.finishReason})"
                    break

                for call in message.toolCalls:
                    if self._stopRequested.is_set():
                        break
                    self._notify_observers(AgentEvent(EventType.TOOL_STARTED, call.name))
                    if self._stopRequested.is_set():
                        break
                    result = self._toolManager.execute(call)
                    if result.callId != call.id:
                        raise ValueError("Tool result ID differs from the requested call")
                    if result.success and result.changedPath is not None:
                        if result.changedPath not in changedFiles:
                            changedFiles.append(result.changedPath)
                    content = json.dumps(
                        {"success": result.success, "output": result.output}, ensure_ascii=False
                    )
                    self._context.append(Message("tool", content, toolCallId=result.callId))
                    self._notify_observers(AgentEvent(EventType.TOOL_RESULT, content))
        except Exception as error:
            self._status = TaskStatus.ERROR
            # SDK exceptions may contain request or response data.
            summary = f"Task failed ({type(error).__name__})"

        if self._status == TaskStatus.RUNNING:
            if self._stopRequested.is_set():
                self._status = TaskStatus.STOPPED
                summary = "Stop requested"
            else:
                self._status = TaskStatus.ITERATION_LIMIT
                summary = "LLM iteration limit reached"
        terminal_event = {
            TaskStatus.COMPLETED: EventType.TASK_COMPLETED,
            TaskStatus.STOPPED: EventType.TASK_STOPPED,
            TaskStatus.ITERATION_LIMIT: EventType.TASK_ERROR,
            TaskStatus.ERROR: EventType.TASK_ERROR,
        }[self._status]
        self._notify_observers(AgentEvent(terminal_event, summary))
        return TaskResult(self._status, summary, changedFiles)

    def stop(self) -> None:
        self._stopRequested.set()

    def add_observer(self, observer: AgentObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def remove_observer(self, observer: AgentObserver) -> None:
        self._observers.remove(observer)

    def _build_context(self) -> None:
        # replace copies constructor fields and initializes a fresh message history.
        self._context = replace(self._context)

    def _notify_observers(self, event: AgentEvent) -> None:
        for observer in self._observers.copy():
            observer.on_event(event)
