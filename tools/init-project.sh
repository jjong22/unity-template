#!/usr/bin/env bash
# 템플릿으로 만든 새 저장소에서 한 번 실행: bash tools/init-project.sh "My Game" ["My Studio"]
# 템플릿의 ProjectSettings를 그대로 쓰면 모든 프로젝트가 같은 productName·productGUID를 갖는다.
#  - productName: 창 제목, 빌드 파일 이름, Application.productName
#  - productGUID: 프로젝트 고유 ID. 같으면 Unity 클라우드 서비스·분석·크래시 리포트에서 프로젝트가 섞일 수 있다
#  - cloudProjectId/organizationId: 템플릿 작성자의 Unity Cloud 프로젝트 연결 → 비움
#  - 데스크톱 빌드의 PlayerPrefs 저장 위치가 companyName/productName이라 이름이 같으면 저장 데이터가 겹친다
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
NAME="${1:?사용법: bash tools/init-project.sh \"게임 이름\" [\"회사 이름\"]}"
COMPANY="${2:-DefaultCompany}"
F=ProjectSettings/ProjectSettings.asset
[[ -f $F ]] || { echo "$F 없음" >&2; exit 1; }

GUID=$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')
# 식별자 기본값(com.DefaultCompany.<이름>)도 함께 갱신: 공백 등은 제거
ID_NAME=$(printf '%s' "$NAME" | tr -cd 'A-Za-z0-9')
ID_COMPANY=$(printf '%s' "$COMPANY" | tr -cd 'A-Za-z0-9')

python_edit() {
  local py; for py in python3 python "py -3"; do $py -c "" >/dev/null 2>&1 && { $py - "$@"; return; }; done
  echo "Python 3를 찾지 못함" >&2; exit 1
}
python_edit "$F" "$NAME" "$COMPANY" "$GUID" "$ID_COMPANY" "$ID_NAME" <<'PY'
import re, sys
path, name, company, guid, idc, idn = sys.argv[1:]
s = open(path, encoding="utf-8", newline="").read()
s = re.sub(r"(?m)^(  productName: ).*$", lambda m: m.group(1) + name, s, count=1)
s = re.sub(r"(?m)^(  companyName: ).*$", lambda m: m.group(1) + company, s, count=1)
s = re.sub(r"(?m)^(  productGUID: )[0-9a-f]{32}$", lambda m: m.group(1) + guid, s, count=1)
# Unity Cloud 연결 해제: 템플릿을 만든 사람의 클라우드 프로젝트·조직에 묶이지 않게 비운다
for key in ("cloudProjectId", "organizationId", "projectName"):
    s = re.sub(rf"(?m)^(  {key}:).*$", lambda m: m.group(1) + " ", s, count=1)
# applicationIdentifier 블록(플랫폼별 번들 ID)만 com.회사.제품 으로 교체
def fix_ids(m):
    return re.sub(r"(?m)^(    \w+: ).*$", lambda x: x.group(1) + f"com.{idc}.{idn}", m.group(0))
s = re.sub(r"(?m)^  applicationIdentifier:\n(?:    .*\n)+", fix_ids, s, count=1)
open(path, "w", encoding="utf-8", newline="").write(s)
PY
echo "[init] productName=$NAME companyName=$COMPANY productGUID=$GUID"
echo "[init] 확인 후 커밋: git add $F && git commit -m \"chore: init project identity\""
