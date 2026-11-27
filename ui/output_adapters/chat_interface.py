import json

from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Input
from textual.worker import Worker, WorkerState

from agent.core.agent_executor import AgentExecutor
from agent.core.observer import AgentEvent
from agent.data_types import EventType, TaskResult
from ui.output_adapters.callbacks import TuiCallback
from ui.output_adapters.chat_message import ChatMessage


class ChatInterface(App):
    BINDINGS = [Binding("f2", "stop", "작업 중단", priority=True)]
    CSS = """
    #messages { padding: 0 1; }
    ChatMessage { width: 1fr; margin-bottom: 1; }
    .user-message { color: $accent; }
    Horizontal { height: auto; }
    Input { width: 1fr; }
    """

    def __init__(self, agent: AgentExecutor) -> None:
        super().__init__()
        self._agent = agent
        self._worker: Worker[TaskResult] | None = None

    def compose(self) -> ComposeResult:
        yield VerticalScroll(id="messages")
        with Horizontal():
            yield Input(placeholder="개발 요청을 입력하고 Enter를 누르세요")
            yield Button("중단 (F2)", id="stop", disabled=True)

    def on_mount(self) -> None:
        self._agent.add_observer(TuiCallback(self))
        self.query_one("#messages", VerticalScroll).anchor()
        self.query_one(Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if self._worker is not None or not event.value.strip():
            return
        self.query_one("#messages", VerticalScroll).mount(ChatMessage("사용자", event.value))
        event.input.value = ""
        event.input.disabled = True
        self.query_one("#stop", Button).disabled = False
        self._start_worker(event.value)

    def _start_worker(self, prompt: str) -> None:
        self._worker = self.run_worker(
            lambda: self._agent.run(prompt), thread=True, exit_on_error=False
        )

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        if event.worker is not self._worker:
            return
        if event.state in (WorkerState.PENDING, WorkerState.RUNNING):
            return

        messages = self.query_one("#messages", VerticalScroll)
        if event.state == WorkerState.CANCELLED:
            self.action_stop()
            messages.mount(ChatMessage("Worker", "취소됨. Agent 반환을 확인할 수 없어 입력을 잠갔습니다."))
            return
        if event.state == WorkerState.ERROR:
            error = type(event.worker.error).__name__
            messages.mount(ChatMessage("Worker", f"실행 오류 ({error})"))
        else:
            self.render_result(event.worker.result)

        self._worker = None
        self.query_one("#stop", Button).disabled = True
        prompt = self.query_one(Input)
        prompt.disabled = False
        prompt.focus()

    @on(Button.Pressed, "#stop")
    def action_stop(self) -> None:
        stop = self.query_one("#stop", Button)
        if self._worker is None or stop.disabled:
            return
        stop.disabled = True
        self._agent.stop()
        self.query_one("#messages", VerticalScroll).mount(ChatMessage("진행", "중단을 요청했습니다."))

    def render_event(self, event: AgentEvent) -> None:
        match event.type:
            case EventType.TASK_STARTED:
                # run() clears its stop flag before emitting TASK_STARTED.
                if self.query_one("#stop", Button).disabled:
                    self._agent.stop()
                text = "작업을 시작했습니다."
            case EventType.LLM_REQUEST:
                text = "모델에 응답을 요청합니다."
            case EventType.TOOL_STARTED:
                text = f"도구 실행 · {event.message}"
            case EventType.TOOL_RESULT:
                success = json.loads(event.message)["success"]
                text = "도구 실행 성공" if success else "도구 실행 실패"
            case EventType.TASK_COMPLETED:
                text = "최종 응답을 받았습니다."
            case EventType.TASK_STOPPED:
                text = "Agent가 중단 요청을 반영했습니다."
            case EventType.TASK_ERROR:
                text = "Agent가 작업을 계속할 수 없습니다."
        self.query_one("#messages", VerticalScroll).mount(ChatMessage("진행", text))

    def render_result(self, result: TaskResult) -> None:
        paths = "\n".join(str(path) for path in result.changedFiles) or "없음"
        text = f"{result.summary}\n\n변경 파일\n{paths}"
        self.query_one("#messages", VerticalScroll).mount(
            ChatMessage(f"Agent · {result.status.name}", text)
        )
