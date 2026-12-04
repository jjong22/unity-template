# Unity Project Template

새 Unity 프로젝트용 GitHub 템플릿. Git LFS, Smart Merge, `.meta` 검사 CI, 브랜치 보호, Claude Code 훅이 미리 들어 있다.

## 들어 있는 것

| 파일 | 역할 |
|---|---|
| `.gitignore` | `Library/`, `Temp/` 같은 자동 생성물과 IDE 파일 제외 |
| `.gitattributes` | 텍스트는 LF 고정, Unity YAML은 Smart Merge, 바이너리는 Git LFS |
| `.editorconfig` | C# 네이밍 규칙(IDE1006). private 필드 `_camelCase` |
| `.github/workflows/checks.yml` | PR마다 `.meta` 누락/orphan, LFS 누락 검사 |
| `.github/` 템플릿 | PR 체크리스트, 버그/작업 이슈 폼 |
| `.claude/` | Claude Code 훅: main·develop 직접 커밋/push 차단, `.meta`/씬 편집 차단, 컴파일 검사, 3번 막히면 사용자에게 질문 |
| `CLAUDE.md` | Claude에게 주는 프로젝트 규칙 (프로젝트마다 `[ ]` 채우기) |
| `tools/setup.sh` | PC별 1회: LFS 설치, UnityYAMLMerge 등록 |
| `tools/setup-github.sh` | 저장소별 1회: develop 생성, 기본 브랜치, ruleset |

## 새 프로젝트 시작 순서

### 1. 저장소 만들기
GitHub에서 **Use this template → Create a new repository**. 템플릿에서는 파일과 브랜치만 복사되고 커밋 기록과 저장소 설정은 따라오지 않는다. 그래서 3번을 저장소마다 해야 한다.

### 2. Unity 프로젝트를 저장소 루트에 넣기
Unity Hub는 비어 있지 않은 폴더에 프로젝트를 만들지 못한다. 그래서:
1. Hub에서 임시 위치에 새 프로젝트 생성
2. `Assets/`, `Packages/`, `ProjectSettings/` 세 폴더만 클론한 저장소 루트로 복사
3. Hub에서 저장소 폴더를 **Add project from disk**로 연다

### 3. 설정 스크립트 (Git Bash)
```bash
bash tools/setup.sh                       # PC마다 1회
bash tools/setup-github.sh <owner>/<repo> # 저장소마다 1회 (gh auth login 필요)
```

### 4. Unity Editor 체크리스트 (git으로 강제할 수 없는 것)
- [ ] **Edit > Project Settings > Editor > Version Control > Mode = Visible Meta Files**
- [ ] **Edit > Project Settings > Editor > Asset Serialization > Mode = Force Text**: 씬·프리팹이 YAML이 되어야 diff와 Smart Merge가 된다
- [ ] **Edit > Preferences > External Tools**에서 IDE 선택 후 **Regenerate project files**: Claude 훅의 `dotnet build`/`dotnet format`이 이 `.csproj`를 쓴다
- [ ] 위 설정 후 첫 커밋: `git add . && git commit -m "chore: init Unity project"`, 그다음 `git lfs ls-files`로 이미지·모델이 LFS에 들어갔는지 확인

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
