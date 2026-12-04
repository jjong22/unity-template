# Unity Project Template

클론해서 Unity Hub로 바로 여는 GitHub 템플릿. **Unity 6.3 LTS (6000.3.28f1) + URP (Universal 3D)** 빈 프로젝트에 Git LFS, Smart Merge, `.meta` 검사 CI, 브랜치 보호, Claude Code 훅, MCP for Unity가 미리 들어 있다.

## 들어 있는 것

| 파일 | 역할 |
|---|---|
| `Assets/`, `Packages/`, `ProjectSettings/` | URP Universal 3D 빈 프로젝트 (SampleScene, PC/Mobile 렌더러, Input System) |
| `.gitignore` | `Library/`, `Temp/` 같은 자동 생성물과 IDE 파일 제외 |
| `.gitattributes` | 텍스트는 LF 고정, Unity YAML은 Smart Merge, 바이너리는 Git LFS |
| `.editorconfig` | C# 네이밍 규칙(IDE1006). private 필드 `_camelCase` |
| `.github/workflows/checks.yml` | PR마다 `.meta` 누락/orphan, LFS 누락 검사 |
| `.github/` 템플릿 | PR 체크리스트, 버그/작업 이슈 폼 |
| `.claude/` | Claude Code 훅: main·develop 직접 커밋/push 차단, `.meta`/씬 편집 차단, 컴파일 검사, 3번 막히면 사용자에게 질문 |
| `CLAUDE.md` | Claude에게 주는 프로젝트 규칙 (프로젝트마다 `[ ]` 채우기) |
| `tools/setup.sh` | PC별 1회: LFS 설치, UnityYAMLMerge 등록 |
| `tools/init-project.sh` | 저장소별 1회: productName·productGUID·번들 ID 교체, Unity Cloud 연결 해제 |
| `tools/setup-github.sh` | 저장소별 1회: develop 생성, 기본 브랜치, ruleset |

## 새 프로젝트 시작 순서

### 1. 저장소 만들기
GitHub에서 **Use this template → Create a new repository**. 템플릿에서는 파일과 브랜치만 복사되고 커밋 기록과 저장소 설정은 따라오지 않는다. 그래서 2번의 스크립트를 저장소마다 실행해야 한다.

### 2. 클론 후 설정 (Git Bash)
```bash
git clone https://github.com/<owner>/<repo>.git && cd <repo>
bash tools/setup.sh                          # PC마다 1회: LFS, Smart Merge
bash tools/init-project.sh "My Game" "Me"    # 저장소마다 1회: 프로젝트 이름·GUID
bash tools/setup-github.sh <owner>/<repo>    # 저장소마다 1회: develop, ruleset (gh auth login 필요)
```
`init-project.sh`가 바꾼 `ProjectSettings.asset`은 `feature/init` 브랜치에서 커밋하고 PR로 develop에 병합한다.

### 3. Unity Hub에서 열기
Hub → **Add → Add project from disk** → 클론한 폴더. 처음 열 때 `Library/`를 새로 만드느라 몇 분 걸린다. 버전이 다른 에디터로 열면 업그레이드 확인 창이 뜨니, 팀원 모두 **6000.3.28f1**을 설치해 둘 것.

### 4. 확인 체크리스트
- [x] Version Control = Visible Meta Files, Asset Serialization = Force Text: 템플릿의 `ProjectSettings`에 이미 들어 있다. 누가 바꾸면 PR diff에 `EditorSettings.asset`이 보이니 리뷰 때 확인
- [ ] **Edit > Preferences > External Tools**에서 IDE 선택 후 **Regenerate project files**: Claude 훅의 `dotnet build`/`dotnet format`이 이 `.csproj`를 쓴다
- [ ] 이미지·모델을 처음 추가한 PR에서 `git lfs ls-files`로 LFS에 들어갔는지 확인

## 브랜치 전략

```
main          ●─────────────────●        릴리스 가능 상태
               \               / PR
develop         ●────●────────●──●       통합 브랜치 (기본 브랜치)
                 \  / PR  \  / PR
feature/dash      ●●      ●●            모든 작업은 여기서
fix/wall-clip
```

- **`main`과 `develop` 모두 직접 커밋·push 금지.** 작업은 `develop`에서 `feature/*`(또는 `fix/*`)를 따서 하고 PR로 `develop`에 병합한다. 릴리스할 때 `develop` → `main` PR.
- 두 브랜치 공통 ruleset: PR 필수, force push·삭제 금지, `meta-check` 통과 필수.
- 승인 수는 0. 혼자 개발할 때 자기 PR은 스스로 승인할 수 없어서 1 이상이면 머지할 수 없다. 협업자가 생기면 1로 올린다.
- feature 브랜치는 머지 후 자동 삭제된다(`delete_branch_on_merge`).
- Claude Code 훅도 같은 원칙으로 `main`/`develop` 직접 push를 막는다. 서버 쪽 ruleset이 진짜 방어선이고, 훅은 실수를 일찍 잡아 주는 장치다.
- private 저장소의 ruleset은 **GitHub Pro 이상**에서 동작한다. 학생은 GitHub Student Developer Pack으로 Pro를 무료로 받을 수 있다.

```bash
git switch develop && git pull
git switch -c feature/dash
# ...작업, 커밋...
git push -u origin feature/dash   # 이후 GitHub에서 develop 대상으로 PR
```

## MCP for Unity
`Packages/manifest.json`에 [MCP for Unity](https://github.com/CoplayDev/unity-mcp)가 `#v10.3.0` 태그로 고정돼 있다. `#main`으로 두면 클론 시점마다 다른 커밋을 받을 수 있어서 태그로 고정했다. 올릴 때는 manifest의 태그를 바꾼다.

Claude Code와 연결하는 설정은 PC마다 사용자 설정에 저장되어 저장소에 들어가지 않는다. 에디터에서 **Window > MCP for Unity**를 열고 Claude Code 연결 설정을 한 번 해 줄 것.

## Git LFS 용량
GitHub Free/Pro 개인 계정은 LFS 저장 10 GiB, 대역폭 월 10 GiB가 무료다. 넘으면 결제 수단·예산 설정에 따라 그달 LFS 사용이 막힌다. 그래서 CI는 LFS 파일을 받지 않는다(`lfs: false`). 원본 소스 파일(`.psd`, `.blend`)이 크면 저장소 밖(클라우드 드라이브)에 두고 익스포트 결과만 커밋하는 것도 방법이다.

## Smart Merge
`.gitattributes`에서 씬·프리팹·`.meta` 등을 `merge=unityyamlmerge`로 지정했다. `tools/setup.sh`가 두 가지를 등록한다.
- **merge driver**: `git merge`/`rebase` 때 자동으로 UnityYAMLMerge 실행 (커뮤니티에서 널리 쓰는 방식. Unity 매뉴얼에는 mergetool만 나온다)
- **mergetool**: 충돌이 남으면 `git mergetool --tool=unityyamlmerge` (Unity 매뉴얼 방식)

등록하지 않은 PC에서는 git이 일반 텍스트 병합을 한다. 씬 충돌을 줄이는 가장 확실한 방법은 여전히 **같은 씬을 동시에 고치지 않는 것**이다. 씬을 잘게 나누고(additive scene), 바뀌는 부분은 프리팹으로 뺀다.

## 참고
- [GitHub: Creating a repository from a template](https://docs.github.com/en/repositories/creating-and-managing-repositories/creating-a-repository-from-a-template)
- [GitHub: Git LFS billing](https://docs.github.com/en/billing/concepts/product-billing/git-lfs)
- [Unity Manual: Smart merge](https://docs.unity.com/en-us/engine/6000.0/manual/get-started/project-configuration/version-control/smart-merge)
- [github/gitignore: Unity.gitignore](https://github.com/github/gitignore/blob/main/Unity.gitignore)
