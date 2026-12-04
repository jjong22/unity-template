"""PreToolUse(Read|Write|Edit|MultiEdit) 가드.

Read  : 500줄 넘는 문서를 offset/limit 없이 읽으면 차단 → Grep + 범위 읽기 유도
Write/Edit:
  - Library/, Temp/, obj/, Logs/ : Unity가 생성하는 캐시. 고쳐도 덮어써지고 프로젝트를 깨뜨릴 수 있음 → 차단
  - *.unity, *.prefab            : YAML이지만 fileID/GUID로 얽혀 있어 텍스트 편집은 깨지기 쉬움 → 차단
  - *.meta                       : GUID를 손으로 만들면 충돌/참조 끊김 → 차단 (Unity가 생성하게 둔다)
  - Assets/ThirdParty/           : 외부 에셋(에셋 스토어 등). 업데이트하면 덮어써진다 → 차단
  - ProjectSettings/             : 팀 전체에 영향 → 막지는 않고 사용자에게 확인(ask)
"""
import os

from _common import MAX_DOC_LINES, abs_path, emit, fail, is_big_doc, load_input, project_dir, rel_posix

GENERATED_DIRS = {"Library", "Temp", "obj", "Logs"}
NO_TEXT_EDIT_EXTS = {".unity", ".prefab"}


def main():
    data = load_input()
    tool = data.get("tool_name")
    ti = data.get("tool_input") or {}
    root = project_dir(data)
    fp = ti.get("file_path")
    if not fp:
        return

    if tool == "Read":
        if ti.get("offset") is not None or ti.get("limit") is not None:
            return
        big, _ = is_big_doc(abs_path(fp, root))
        if big:
            fail(data, "read:big", f"[hook] {fp} 는 {MAX_DOC_LINES}줄이 넘는다. 통째로 읽지 말 것.\n"
                  "→ 먼저 Grep으로 필요한 부분의 줄 번호를 찾고, Read에 offset/limit을 줘서 그 범위만 읽을 것.")
        return

    rel = rel_posix(fp, root)
    if rel is None:
        return
    top = rel.split("/", 1)[0]
    ext = os.path.splitext(rel)[1].lower()

    if top in GENERATED_DIRS:
        fail(data, "files:generated", f"[hook] {rel}: {top}/ 는 Unity가 자동 생성하는 폴더다. 수정 금지. "
              "원본(Assets/, Packages/, ProjectSettings/)을 고칠 것.")
    if rel.startswith("Assets/ThirdParty/"):
        fail(data, "files:thirdparty", f"[hook] {rel}: Assets/ThirdParty/ 는 외부 에셋이다. 수정 금지(업데이트하면 덮어써진다).\n"
              "→ 동작을 바꾸려면 _Project 쪽에 래퍼·확장 코드를 만들 것.")
    if ext in NO_TEXT_EDIT_EXTS:
        fail(data, "files:scene", f"[hook] {rel}: 씬/프리팹을 텍스트로 직접 편집하지 말 것(fileID·GUID 참조가 깨지기 쉽다).\n"
              "→ 필요한 변경을 사용자에게 Unity 에디터 작업으로 안내하거나, Editor 스크립트(C#)로 자동화할 것.")
    if ext == ".meta":
        fail(data, "files:meta", f"[hook] {rel}: .meta는 Unity가 만든다. GUID를 직접 쓰거나 고치지 말 것. "
              "새 에셋의 .meta는 Unity 에디터가 포커스를 받으면 자동 생성된다.")
    if top == "ProjectSettings":
        emit({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": f"[hook] {rel}: ProjectSettings는 팀 전체 빌드 설정에 영향을 준다. 정말 수정할까요?",
        }})


if __name__ == "__main__":
    main()
