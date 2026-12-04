#!/usr/bin/env bash
# 클론 직후 한 번 실행 (Windows는 Git Bash에서): bash tools/setup.sh [UnityYAMLMerge 경로]
# git config는 저장소에 커밋되지 않으므로 PC마다 직접 등록해야 한다. 그걸 대신 해 주는 스크립트.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

# 1) Git LFS: 훅 설치 + 이미 받은 포인터를 실제 파일로 교체
if ! git lfs version >/dev/null 2>&1; then
  echo "[setup] git-lfs가 없음. https://git-lfs.com 에서 설치 후 다시 실행." >&2
  exit 1
fi
git lfs install --local
git lfs pull

# 2) UnityYAMLMerge 경로 찾기 (인자 > ProjectVersion.txt 버전 > Hub에 설치된 최신 버전)
find_yamlmerge() {
  local ver="" base tail f last=""
  [[ -f ProjectSettings/ProjectVersion.txt ]] && ver=$(sed -n 's/^m_EditorVersion: //p' ProjectSettings/ProjectVersion.txt | tr -d '\r')
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) base="/c/Program Files/Unity/Hub/Editor"; tail="Editor/Data/Tools/UnityYAMLMerge.exe" ;;
    Darwin)               base="/Applications/Unity/Hub/Editor";    tail="Unity.app/Contents/Tools/UnityYAMLMerge" ;;
    *)                    base="$HOME/Unity/Hub/Editor";             tail="Editor/Data/Tools/UnityYAMLMerge" ;;
  esac
  # 프로젝트 버전과 같은 에디터가 있으면 그것, 없으면 설치된 것 중 마지막(정렬상 최신)
  if [[ -n "$ver" && -f "$base/$ver/$tail" ]]; then echo "$base/$ver/$tail"; return; fi
  for f in "$base"/*/"$tail"; do [[ -f "$f" ]] && last="$f"; done
  [[ -n "$last" ]] && echo "$last"
}

YM="${1:-$(find_yamlmerge || true)}"
if [[ -z "$YM" || ! -f "$YM" ]]; then
  echo "[setup] UnityYAMLMerge를 못 찾음. 경로를 인자로 주고 다시 실행:" >&2
  echo "        bash tools/setup.sh \"/c/Program Files/Unity/Hub/Editor/<버전>/Editor/Data/Tools/UnityYAMLMerge.exe\"" >&2
  exit 1
fi
echo "[setup] UnityYAMLMerge: $YM"

# 2-a) merge driver: .gitattributes의 merge=unityyamlmerge 파일을 git merge/rebase 때 자동 병합
git config --local merge.unityyamlmerge.name "Unity SmartMerge (UnityYAMLMerge)"
git config --local merge.unityyamlmerge.driver "'$YM' merge -p %O %B %A %A"
git config --local merge.unityyamlmerge.recursive binary

# 2-b) mergetool: 자동 병합이 실패해 충돌이 남았을 때 `git mergetool`로 수동 실행 (Unity 매뉴얼 방식)
git config --local mergetool.unityyamlmerge.cmd "'$YM' merge -p \"\$BASE\" \"\$REMOTE\" \"\$LOCAL\" \"\$MERGED\""
git config --local mergetool.unityyamlmerge.trustExitCode false

echo "[setup] 완료. 확인: git config --local --get-regexp 'merge|lfs'"
