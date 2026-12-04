"""Assets/ 의 .meta 정합성 검사.

사용: check_meta.py post   (PostToolUse/Bash: 명령이 Assets를 건드렸을 때만 검사)
      check_meta.py stop   (Stop: 작업을 마치기 전 최종 검사)

- 고아 .meta (원본 없는 .meta)  → 에러(exit 2). 거의 항상 이동/삭제 때 .meta를 빠뜨린 것.
- .meta 없는 에셋              → 안내만. 새로 만든 파일은 Unity가 포커스될 때 .meta를 만들기 때문에
                                정상일 수 있다. 그래서 Write/Edit 직후에는 검사하지 않는다.
"""
import os
import sys

from _common import emit, fail, load_input, project_dir, reset_failure, stop_gate


def unity_ignored(name):
    # Unity가 임포트하지 않는 이름: 숨김(.xxx), 물결표로 끝남(xxx~), cvs, *.tmp
    return name.startswith(".") or name.endswith("~") or name.lower() == "cvs" or name.endswith(".tmp")


def scan(assets):
    orphans, missing = [], []
    for dirpath, dirnames, filenames in os.walk(assets):
        dirnames[:] = [d for d in dirnames if not unity_ignored(d)]
        names = set(filenames) | set(dirnames)
        for f in filenames:
            if unity_ignored(f):
                continue
            if f.endswith(".meta"):
                if f[:-5] not in names:
                    orphans.append(os.path.join(dirpath, f))
            elif f + ".meta" not in names:
                missing.append(os.path.join(dirpath, f))
        for d in dirnames:
            if d + ".meta" not in names:
                missing.append(os.path.join(dirpath, d) + "/")
    return orphans, missing


def fmt(paths, root, limit=15):
    rel = [os.path.relpath(p, root).replace("\\", "/") for p in sorted(paths)]
    more = f"\n  ... 외 {len(rel) - limit}개" if len(rel) > limit else ""
    return "\n".join("  " + r for r in rel[:limit]) + more


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "stop"
    data = load_input()
    root = project_dir(data)
    assets = os.path.join(root, "Assets")
    if not os.path.isdir(assets):
        return

    if mode == "post":
        cmd = (data.get("tool_input") or {}).get("command") or ""
        if "Assets" not in cmd:
            return  # 매 Bash마다 전체 스캔하지 않도록

    orphans, missing = scan(assets)

    if orphans:
        msg = ("[hook] 원본이 없는 고아 .meta가 있다:\n" + fmt(orphans, root) +
               "\n→ 이동했다면 .meta도 새 위치로 `git mv`, 삭제했다면 .meta도 삭제할 것. "
               ".meta를 새로 만들지 말고 기존 .meta를 옮겨야 GUID(참조)가 유지된다.")
        if mode == "stop":
            stop_gate(data, "meta:orphan", msg)
        fail(data, "meta:orphan", msg)
    reset_failure(data, "meta:orphan")

    if mode == "stop" and missing:
        emit({"systemMessage": "[hook] .meta가 아직 없는 에셋(Unity 에디터로 돌아가면 자동 생성됨, "
                               "직접 만들지 말 것):\n" + fmt(missing, root)})


if __name__ == "__main__":
    main()
