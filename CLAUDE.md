# CLAUDE.md

<!-- 프로젝트를 만들면 아래 [ ] 항목부터 채울 것. 길어질수록 매 세션 컨텍스트를 잡아먹으니 짧게 유지. -->

## 프로젝트
- 게임: [ ] 한 줄 설명
- Unity 버전: 6000.3.28f1 (Unity 6.3 LTS). 임의로 업그레이드 금지
- 렌더 파이프라인: URP. 렌더러는 `Assets/Settings/PC_Renderer`, `Mobile_Renderer`
- 입력: Input System 전용 (`Assets/InputSystem_Actions.inputactions`). `UnityEngine.Input` 클래스 사용 금지
- MCP for Unity가 설치되어 있다. 연결돼 있으면 씬·프리팹·컴포넌트 조작은 `.unity` 텍스트 편집 대신 MCP 도구로 한다

## 폴더 구조
- `Assets/_Project/Scripts/` 게임 코드 (asmdef로 Runtime / Editor / Tests 분리)
- `Assets/_Project/Prefabs/`, `Scenes/`, `Art/`, `Audio/`
- `Assets/Plugins/`, 서드파티 에셋은 수정하지 말 것
- `Library/`, `Temp/`, `Logs/`, `UserSettings/`는 자동 생성물이라 읽거나 편집하지 말 것 (훅이 차단)

## 규칙
- C# 네이밍은 `.editorconfig`를 따른다: 타입·메서드·프로퍼티 PascalCase, private 필드 `_camelCase`, 인터페이스 `I` 접두사.
- 인스펙터 노출은 `public` 필드 대신 `[SerializeField] private`.
- 새 파일·폴더를 만들면 `.meta`가 필요하다. Claude는 `.meta`를 직접 만들지 않는다(훅이 차단). 파일을 옮기거나 지울 때는 `.meta`도 같이 옮기거나 지울 것.
- `.unity`/`.prefab`은 텍스트로 편집하지 않는다(훅이 차단). 씬·프리팹 변경이 필요하면 에디터에서 할 작업을 단계별로 안내하거나 Editor 스크립트를 작성할 것.
- `ProjectSettings/` 수정은 훅이 사용자 확인을 요구한다.
- `Update()`에서 `GetComponent`, `Find`, LINQ, 문자열 결합 같은 할당·탐색을 하지 않는다.

## Git
- 브랜치: `main`(릴리스) ← PR ← `develop`(통합) ← PR ← `feature/*`, `fix/*`(작업)
- `main`, `develop`에는 직접 커밋·push하지 않는다. 작업 전 `develop`에서 `feature/<이름>` 브랜치를 만들고, 그 브랜치만 push한 뒤 develop 대상 PR을 연다. (훅 + GitHub ruleset이 강제)
- 훅에 같은 이유로 3번 막히면 우회를 시도하지 말고 멈춰서 사용자에게 질문한다.
- 커밋 메시지: `feat: 대시 추가`, `fix: 벽 통과 버그`, `chore:`, `refactor:`, `asset:` 형식.

## 검증
- 컴파일: 작업 끝에 Stop 훅이 `dotnet build`로 검사한다(에디터의 External Tools에서 .csproj 생성 필요).
- 테스트: [ ] Test Runner의 EditMode/PlayMode 테스트 위치
