"""Stop: Claude가 작업을 끝내기 전에 C# 컴파일 에러를 확인한다.

- 무한 루프 방지: '컴파일 실패 → 계속해 → 또 실패 → ...'를 막기 위해 실패 횟수를 센다(_common.stop_gate).
  1~2번째는 고치게 하고, 3번째는 사용자에게 질문하게 하고, 그 뒤로는 종료를 허용한다.
  (stop_hook_active만 쓰면 재시도가 딱 1번으로 제한돼서 카운터 방식으로 바꿨다.)
- git에서 바뀐 .cs가 없으면 건너뛴다(매 응답마다 빌드하지 않도록).
- Unity 에디터 없이 `dotnet build Assembly-CSharp.csproj`로 컴파일만 확인한다.
  (출력은 Unity csproj 설정상 Temp/bin 에 생기며 Unity의 Library/ScriptAssemblies와는 별개)
"""
import glob
import os
import re
import shutil
import subprocess

from _common import load_input, project_dir, reset_failure, stop_gate


def changed_cs(root):
    try:
        out = subprocess.run(["git", "status", "--porcelain", "--", "*.cs"], cwd=root,
                             capture_output=True, text=True, timeout=10)
        return out.returncode == 0 and out.stdout.strip() != ""
    except Exception:
        return False


def main():
    data = load_input()
    root = project_dir(data)
    dotnet = shutil.which("dotnet")
    if not dotnet or not changed_cs(root):
        return

    # Editor 어셈블리가 런타임 어셈블리를 참조하므로 Editor 쪽을 빌드하면 둘 다 확인된다.
    projs = [p for name in ("Assembly-CSharp-Editor.csproj", "Assembly-CSharp.csproj")
             for p in glob.glob(os.path.join(root, name))]
    if not projs:
        return

    try:
        r = subprocess.run([dotnet, "build", projs[0], "-nologo", "-v", "q", "-clp:ErrorsOnly;NoSummary"],
                           cwd=root, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=280)
    except subprocess.TimeoutExpired:
        return
    if r.returncode == 0:
        reset_failure(data, "compile")
        return

    errors = sorted({l.strip() for l in (r.stdout + r.stderr).splitlines() if re.search(r"error CS\d+", l)})
    if not errors:
        return  # 복원 실패 등 컴파일과 무관한 실패는 막지 않는다
    stop_gate(data, "compile", "[hook] C# 컴파일 에러가 있다. 끝내기 전에 고칠 것:\n" + "\n".join("  " + e for e in errors[:25]))


if __name__ == "__main__":
    main()
