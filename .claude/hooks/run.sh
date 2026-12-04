#!/usr/bin/env bash
# 모든 훅의 진입점. Windows(Git Bash)/macOS/Linux에서 쓸 수 있는 Python 3.8+를 찾아 실행한다.
# - Windows의 python3는 MS Store 스텁일 수 있어서, 실제로 실행해 보고 성공한 것만 쓴다.
# - exec로 바꿔치기하므로 stdin(훅 입력 JSON)과 종료 코드(2 = 차단)가 그대로 전달된다.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$1"; shift

for py in python3 python "py -3"; do
  if $py -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >/dev/null 2>&1; then
    exec $py "$DIR/$SCRIPT" "$@"
  fi
done

# Python이 없으면 '조용히 통과'(fail-open). 훅이 개발을 막지 않게 하려는 선택이다.
# 반대로 무조건 막고 싶다면 아래를 exit 2로 바꾼다.
echo "[hook] Python 3.8+를 찾지 못해 $SCRIPT 를 건너뜀" >&2
exit 0
