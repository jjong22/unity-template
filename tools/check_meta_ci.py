#!/usr/bin/env python3
"""Assets/ 아래 .meta 짝 검사 (CI와 로컬 공용).

git에 '커밋된' 파일 목록만 본다. 그래서 로컬 훅(check_meta.py)이 놓친 것,
예를 들어 사람이 직접 커밋하면서 .meta를 빠뜨린 경우를 서버에서 한 번 더 잡는다.

  1) 에셋 파일/폴더에 .meta가 없음  → 다른 PC에서 GUID가 새로 생성되어 참조가 깨진다
  2) .meta만 있고 원본이 없음(orphan) → 빈 폴더(git은 폴더를 추적 안 함)나 삭제 누락

Unity가 임포트하지 않는 이름(숨김 파일, '~'로 끝나는 폴더, *.tmp)은 제외한다.
"""
import subprocess
import sys
from pathlib import PurePosixPath

ROOT = "Assets"


def ignored(path: PurePosixPath) -> bool:
    for part in path.parts:
        if part.startswith(".") or part.endswith("~") or part.lower() == "cvs":
            return True
    return path.suffix == ".tmp"


def main() -> int:
    out = subprocess.run(["git", "ls-files", "-z", "--", ROOT],
                         capture_output=True, check=True).stdout
    tracked = {PurePosixPath(p) for p in out.decode("utf-8").split("\0") if p}
    if not tracked:
        print(f"{ROOT}/ 에 추적 중인 파일이 없음. 검사 생략.")
        return 0

    files = {p for p in tracked if p.suffix != ".meta" and not ignored(p)}
    metas = {p for p in tracked if p.suffix == ".meta" and not ignored(p.with_suffix(""))}

    # 폴더는 git이 추적하는 모든 파일 기준으로 모은다. 빈 폴더를 유지하는 .gitkeep(Unity는 무시)만
    # 들어 있는 폴더도 Unity는 폴더 .meta를 만들기 때문이다. 단 무시되는 폴더(~, .) 안쪽은 제외.
    dirs = set()
    for f in tracked:
        for parent in f.parents:
            if ignored(parent):
                break
            if parent == PurePosixPath(ROOT) or parent == PurePosixPath("."):
                break
            dirs.add(parent)

    missing = sorted(str(a) for a in files | dirs
                     if PurePosixPath(str(a) + ".meta") not in metas)
    orphan = sorted(str(m) for m in metas
                    if m.with_suffix("") not in files and m.with_suffix("") not in dirs)

    for m in missing:
        print(f"::error file={m}::.meta 누락: {m}.meta")
    for o in orphan:
        print(f"::error file={o}::원본 없는 .meta: {o}")
    if missing or orphan:
        print(f"\n.meta 누락 {len(missing)}개, orphan {len(orphan)}개. "
              "Unity 에디터에서 프로젝트를 열어 .meta를 만든 뒤 함께 커밋할 것.")
        return 1
    print(f"OK: 에셋 {len(files)}개, 폴더 {len(dirs)}개 모두 .meta 짝이 맞음.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
