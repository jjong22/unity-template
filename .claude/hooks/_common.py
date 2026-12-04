"""훅 스크립트 공용 유틸.

Claude Code 훅 규약 (https://code.claude.com/docs/en/hooks):
- 입력: stdin으로 JSON (tool_name, tool_input, cwd, stop_hook_active ...)
- exit 0  : 통과. stdout의 JSON은 해석된다(예: permissionDecision, systemMessage).
- exit 2  : 차단. stderr가 Claude에게 전달돼 Claude가 스스로 고치게 된다.
- 그 외   : 비차단 에러. 동작은 계속된다.
"""
import json
import os
import sys

try:  # Windows 콘솔 기본 인코딩(cp949)에서 한글 깨짐 방지
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

# 큰 문서 판정 기준 (guard_files.py, guard_bash.py 공용)
MAX_DOC_LINES = 500
DOC_EXTS = {
    ".md", ".txt", ".rst", ".log", ".csv", ".json", ".yaml", ".yml", ".xml",
    ".unity", ".prefab", ".asset",  # Unity YAML 직렬화 파일은 수만 줄이 흔하다
}


def load_input():
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    try:
        return json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return {}


def project_dir(data):
    return os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd())


def abs_path(path, base):
    if not path:
        return None
    p = path.replace("\\", "/") if os.sep == "/" else path
    return os.path.abspath(p if os.path.isabs(p) else os.path.join(base, p))


def rel_posix(path, root):
    """프로젝트 기준 상대경로(슬래시 구분). 프로젝트 밖이면 None."""
    ap = abs_path(path, root)
    if ap is None:
        return None
    try:
        r = os.path.relpath(ap, root)
    except ValueError:  # Windows: 다른 드라이브
        return None
    r = r.replace("\\", "/")
    return None if r == ".." or r.startswith("../") else r


def count_lines(path, stop_after=None):
    """줄 수를 센다. stop_after를 넘으면 거기서 멈춘다(큰 파일에서 빠르게)."""
    n = 0
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                n += chunk.count(b"\n")
                if stop_after is not None and n > stop_after:
                    return n
    except OSError:
        return 0
    return n


def is_big_doc(path):
    ext = os.path.splitext(path)[1].lower()
    if ext not in DOC_EXTS or not os.path.isfile(path):
        return False, 0
    n = count_lines(path, stop_after=MAX_DOC_LINES)
    return n > MAX_DOC_LINES, n


def block(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


# ---------- 실패 카운터 ----------
# 같은 규칙에 같은 사용자 턴 안에서 MAX_FAILURES번 막히면, 더 시도하지 말고 사용자에게 질문하게 한다.
# 상태는 세션별 JSON 파일(OS 임시 폴더)에 저장하고, 사용자가 새 메시지를 보내면
# UserPromptSubmit 훅(reset_failures.py)이 지운다. 즉 "사용자 메시지 1번당 3번까지".
MAX_FAILURES = 3
ASK_USER = ("\n\n[hook] 같은 문제로 {n}번째 막혔다. 더 시도하지 말 것. "
            "지금까지 시도한 방법과 막힌 이유를 짧게 정리하고, 어떻게 할지 사용자에게 질문한 뒤 멈출 것"
            "(AskUserQuestion 도구가 있으면 그것을 사용).")


def _state_file(data):
    import re
    import tempfile
    sid = re.sub(r"[^\w.-]", "_", str(data.get("session_id") or "no-session"))
    d = os.path.join(tempfile.gettempdir(), "claude-hooks")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, sid + ".json")


def _load_state(data):
    try:
        with open(_state_file(data), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_state(data, state):
    try:
        with open(_state_file(data), "w", encoding="utf-8") as f:
            json.dump(state, f)
    except OSError:
        pass


def bump_failure(data, key):
    state = _load_state(data)
    state[key] = state.get(key, 0) + 1
    _save_state(data, state)
    return state[key]


def reset_failure(data, key):
    state = _load_state(data)
    if state.pop(key, None) is not None:
        _save_state(data, state)


def reset_all_failures(data):
    try:
        os.remove(_state_file(data))
    except OSError:
        pass


def fail(data, key, msg):
    """block()과 같지만 실패 횟수를 세고, MAX_FAILURES번째부터는 사용자에게 질문하라고 덧붙인다."""
    n = bump_failure(data, key)
    if n >= MAX_FAILURES:
        block(msg + ASK_USER.format(n=n))
    block(msg + f"\n(같은 문제 {n}/{MAX_FAILURES}회째)")


def stop_gate(data, key, msg):
    """Stop 훅 전용. 1~2번째: 종료를 막고 고치게 함 / 3번째: 사용자에게 질문하게 함 /
    4번째 이후: 이미 질문했으므로 종료를 허용하고 사용자 화면에만 알림.
    (이 카운터가 무한 루프를 막는다. stop_hook_active만 쓰면 재시도가 1번으로 제한된다.)"""
    n = bump_failure(data, key)
    if n > MAX_FAILURES:
        emit({"systemMessage": msg})
    fail_msg = msg + (ASK_USER.format(n=n) if n == MAX_FAILURES else f"\n(같은 문제 {n}/{MAX_FAILURES}회째)")
    block(fail_msg)


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False))
    sys.exit(0)
