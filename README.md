# OOAD4 Coding Agent

Textual 터미널 화면에서 자연어로 개발 작업을 요청하는 Coding Agent입니다. NVIDIA 모델이 필요한 도구를 선택하면 Agent가 프로젝트 파일을 읽거나 수정하고, 요청에 따라 Git 커밋과 GitHub Push를 수행합니다. 이 프로젝트의 목적은 객체지향설계에서 정의한 클래스와 의존 관계가 실제 실행 구조로 어떻게 이어지는지 확인하는 것입니다.

## 실행 방법

**Windows 실행 파일**을 사용할 때는 `NVIDIA_MODEL`에 도구 호출을 지원하는 NVIDIA 모델 ID를, `NVIDIA_API_KEY`에 API 키를 설정합니다. `ooad.exe`가 있는 폴더를 `PATH`에 추가했다면 작업할 프로젝트 폴더에서 실행합니다.

```powershell
cd C:\work\demo
ooad
```

현재 디렉터리가 파일 작업과 Git 명령의 기준이 됩니다. 다른 디렉터리는 `--project`로 지정할 수 있습니다. 아래처럼 `--api-key`에 값을 붙이지 않으면 터미널에서 키를 숨김 입력합니다.

```powershell
ooad --project "C:\work\demo" --model "모델-ID" --api-key
```

**소스에서 실행**하려면 Python 3.12와 uv를 사용합니다. 저장소 루트의 로컬 `.env`에 `NVIDIA_MODEL`과 `NVIDIA_API_KEY`를 설정한 뒤 실행합니다.

```bash
uv run --env-file .env main.py
```

**Enter**로 요청을 보내고 **F2**로 중단을 요청합니다. 진행 중인 모델 호출이 있으면 응답이 돌아오거나 타임아웃이 발생할 때까지 기다릴 수 있습니다. 각 요청은 새 대화 문맥에서 시작합니다. 시스템 프롬프트는 Agent가 프로젝트의 `AGENTS.md`와 이전 작업 요약인 `.OOAD/CONTEXT.md`를 참고하고, 코드 변경 후 다음 요청을 위해 요약을 갱신하도록 안내합니다.

## 클래스 다이어그램과 구현

**1:1 대응의 기준은 UML에 정의된 프로젝트 클래스와 클래스 간 의존 관계입니다.** 두 다이어그램에 함께 등장하는 `AgentExecutor`, `AgentObserver`, `AgentEvent`는 같은 구현을 공유합니다. `App`, `Label`, `Worker`는 Textual이 제공합니다.

### Agent Core와 도구

![Agent Core, 도구 계층 및 데이터 타입의 클래스 다이어그램](docs/coding_agent_core_class_clean.png)

| 설계 요소 | 구현에서의 관계 |
|---|---|
| Agent 실행 | `AgentExecutor`는 `ProjectContext`에 메시지를 쌓고 `LLMClient.chat()`을 호출합니다. 도구 호출은 `ToolManager`에 위임하고 최종 상태와 변경 파일을 `TaskResult`로 반환합니다. |
| 도구 선택 | `ToolManager`는 함수 이름으로 등록된 `Tool`을 찾아 `execute()`를 호출합니다. 파일 도구와 Git 도구 모두 같은 경로를 사용합니다. |
| Template Method | `Tool.execute()`는 `SecurityManager.check()`가 반환한 `PermissionDecision`을 확인합니다. 허용된 호출만 `FileTool` 또는 `CommandTool`의 `_perform()`에 전달합니다. 두 도구는 같은 `SecurityManager` 인스턴스를 사용합니다. |
| 데이터 전달 | `LLMResponse`의 `Message`에 담긴 `ToolCall.id`와 `ToolResult.callId`를 연결해 도구 결과를 다음 모델 요청에 전달합니다. |

**공유 상수의 범위.** `GITHUB_REPO_URL`은 GitHub HTTPS 저장소 주소 형식을 나타내는 모듈 수준의 정규식 상수입니다. `SecurityManager`는 `origin` 등록 시 입력한 URL을, `CommandTool`은 Push 직전 Git이 실제로 사용할 URL을 이 패턴으로 검사합니다. 따라서 두 모듈 사이에는 상수 참조가 하나 있습니다. 이 참조는 클래스나 인스턴스 간 연관을 추가하지 않으므로 UML 클래스의 1:1 대응 범위에서 제외합니다. [권한 검사 구현](tools/security_manager.py) · [Git 실행 구현](tools/command_tool.py)

### TUI와 Observer

![Textual TUI와 Agent Observer의 클래스 다이어그램](docs/coding_agent_tui_class_clean.png)

`App`을 상속한 `ChatInterface`는 요청을 `ChatMessage`로 표시하고, 한 번에 하나의 Textual Thread Worker에서 `AgentExecutor.run()`을 실행합니다. `ChatMessage`는 `Label`을 상속합니다.

Agent는 진행 상황을 `AgentEvent`로 만들어 등록된 `AgentObserver`에 전달합니다. `TuiCallback`은 `call_from_thread()`로 UI 스레드에서 화면을 갱신합니다. Worker가 반환하면 `ChatInterface`가 `TaskResult`를 표시합니다. 이 구조에서 Agent Core는 Textual에 의존하지 않습니다. 선택적 Observer인 `FileLogCallback`은 기본 실행 시 등록하지 않습니다. [객체 조립](main.py) · [TUI 구현](ui/output_adapters/chat_interface.py) · [Observer 구현](ui/output_adapters/callbacks.py)

## 지원 도구

| 도구 | 지원하는 작업 |
|---|---|
| `FileTool` | `list_files`로 디렉터리의 직계 항목 조회, `read_file`로 UTF-8 파일 읽기, `write_file`로 파일 생성 및 전체 내용 수정 |
| `CommandTool` | `git status --short`, `git diff`, `git diff --stat`, `git diff --cached`, `git log -5 --oneline`으로 상태·변경·이력 조회 |
| `CommandTool` | `git init`, `git add <files>`, `git commit -m <message>`, `git remote add origin <url>`, `git push -u origin main`으로 사용자가 요청한 변경 게시 |

GitHub 게시에는 로컬 Git에 설정한 커밋 작성자 이름·이메일과 대상 저장소에 Push할 수 있는 HTTPS 인증이 필요합니다. Agent는 스테이징된 변경을 보고 커밋 메시지를 작성하며, Push 대상은 `origin`의 `main` 브랜치로 제한됩니다.
