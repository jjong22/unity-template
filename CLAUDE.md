# CLAUDE.md

<!-- 프로젝트를 만들면 아래 [ ] 항목부터 채울 것. 길어질수록 매 세션 컨텍스트를 잡아먹으니 짧게 유지. -->

## 프로젝트
- 게임: [ ] 한 줄 설명
- Unity 버전: 6000.3.28f1 (Unity 6.3 LTS). 임의로 업그레이드 금지
- 렌더 파이프라인: URP. 렌더러는 `Assets/Settings/PC_Renderer`, `Mobile_Renderer`
- 입력: Input System 전용 (`Assets/InputSystem_Actions.inputactions`). `UnityEngine.Input` 클래스 사용 금지
- MCP for Unity가 설치되어 있다. 연결돼 있으면 씬·프리팹·컴포넌트 조작은 `.unity` 텍스트 편집 대신 MCP 도구로 한다

## 폴더 구조
```
Assets/
  _Project/                 우리 게임 코드·에셋 전부
    Core/                   공용 코드 (Game.Core.asmdef). 기능끼리 공유하는 것만
    Features/<기능>/        기능 단위 폴더: Scripts/(asmdef), Prefabs/, Art/
    Features/_FeatureTemplate/  새 기능을 만들 때 복사하는 틀 (직접 코드 넣지 말 것)
    Scenes/
  _Sandbox/                 개인 실험. Editor 전용 asmdef라 빌드에서 빠짐. 린트는 경고만
  ThirdParty/               외부 에셋(에셋 스토어 등). 수정 금지 (훅이 차단)
  Settings/                 URP 파이프라인·렌더러 에셋
```
- 새 기능: `_FeatureTemplate`을 `Features/<기능>`으로 복사하고 asmdef 파일 이름과 `name`·`rootNamespace`를 `Game.Features.<기능>`으로 바꾼다. 안 바꾸면 asmdef 이름 중복으로 컴파일 에러가 난다. 복사한 폴더의 `.meta`는 지우고 Unity가 새로 만들게 할 것(GUID 중복 방지).
- 기능끼리 직접 참조하지 말고 `Core`의 인터페이스·이벤트를 거친다.
- `_Project` 코드는 `_Sandbox`(Game.Sandbox)를 참조할 수 없다. asmdef 참조가 없어 컴파일이 안 되고, 훅도 막는다.
- 네임스페이스: `Game.Core`, `Game.Features.<기능>`, `Game.Sandbox`.
- `Library/`, `Temp/`, `Logs/`, `UserSettings/`는 자동 생성물이라 읽거나 편집하지 말 것 (훅이 차단)

## 문서
- 기능을 구현·수정하기 전에 `docs/features/<기능>.md`를 먼저 읽는다. 없으면 `docs/features/_Template.md`로 만들자고 사용자에게 제안한다.
- 구현이 스펙과 달라지면 같은 PR에서 스펙도 고친다. 규칙은 `docs/README.md`.
- 밸런스 수치는 코드에 하드코딩하지 않고 CSV 또는 ScriptableObject(`Features/<기능>/Data/`)에 둔다.
- 아트 원본·장문 기획서는 저장소 밖에 있다. 스펙의 링크로만 참조한다.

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
