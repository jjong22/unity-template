#!/usr/bin/env bash
# 템플릿으로 새 저장소를 만든 뒤 한 번 실행: bash tools/setup-github.sh <owner>/<repo>
# 템플릿에서 복사되는 건 파일·브랜치뿐이라 브랜치 보호 같은 '설정'은 저장소마다 다시 걸어야 한다.
# 필요: gh CLI 로그인(gh auth login). private 저장소의 ruleset은 GitHub Pro 이상(학생은 Student Pack으로 무료).
set -euo pipefail
REPO="${1:?사용법: bash tools/setup-github.sh <owner>/<repo>}"

# 1) main에서 develop 브랜치 생성 (이미 있으면 건너뜀)
if ! gh api "repos/$REPO/branches/develop" >/dev/null 2>&1; then
  SHA=$(gh api "repos/$REPO/git/ref/heads/main" --jq .object.sha)
  gh api -X POST "repos/$REPO/git/refs" -f ref=refs/heads/develop -f sha="$SHA" >/dev/null
  echo "[github] develop 생성"
fi

# 2) 기본 브랜치를 develop으로: PR의 기본 대상이 develop이 되고, 클론하면 develop이 체크아웃된다
gh api -X PATCH "repos/$REPO" -f default_branch=develop \
  -F delete_branch_on_merge=true -F allow_auto_merge=true >/dev/null
echo "[github] 기본 브랜치 = develop, 머지 후 브랜치 자동 삭제"

# 3) ruleset: main·develop 모두 PR로만 병합, force push·삭제 금지, meta-check·hook-tests 통과 필수
#    작업은 develop에서 feature/* 브랜치를 따서 하고 PR로 develop에 병합, 릴리스 때 develop → main PR.
#    승인 수 0: 혼자 개발할 때 자기 PR은 스스로 approve할 수 없어서 1 이상이면 영원히 못 머지한다.
gh api -X POST "repos/$REPO/rulesets" --input - >/dev/null <<'JSON'
{
  "name": "protect-main-develop",
  "target": "branch",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["refs/heads/main", "refs/heads/develop"], "exclude": [] } },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "pull_request", "parameters": {
        "required_approving_review_count": 0,
        "dismiss_stale_reviews_on_push": false,
        "require_code_owner_review": false,
        "require_last_push_approval": false,
        "required_review_thread_resolution": false } },
    { "type": "required_status_checks", "parameters": {
        "strict_required_status_checks_policy": false,
        "required_status_checks": [ { "context": "meta-check" }, { "context": "hook-tests" } ] } }
  ]
}
JSON
echo "[github] ruleset 생성 완료: https://github.com/$REPO/settings/rules"
