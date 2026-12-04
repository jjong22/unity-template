"""Stop: Claude가 작업을 끝내기 전에 C# 컴파일 에러를 확인한다.

- 무한 루프 방지: '컴파일 실패 → 계속해 → 또 실패 → ...'를 막기 위해 실패 횟수를 센다(_common.stop_gate).
  1~2번째는 고치게 하고, 3번째는 사용자에게 질문하게 하고, 그 뒤로는 종료를 허용한다.
  (stop_hook_active만 쓰면 재시도가 딱 1번으로 제한돼서 카운터 방식으로 바꿨다.)
- git에서 바뀐 .cs가 없으면 건너뛴다(매 응답마다 빌드하지 않도록).
- Unity 에디터 없이 dotnet build로 컴파일만 확인한다. 빌드 대상 우선순위:
    1) 프로젝트 루트의 *.slnx  (Unity 6+ / IDE 패키지가 생성. .NET SDK 9.0.200+ 필요)
    2) *.sln
    3) Assembly-CSharp-Editor.csproj / Assembly-CSharp.csproj
    4) 그 밖의 모든 *.csproj (코드가 전부 asmdef 안에 있으면 Assembly-CSharp*.csproj가 생기지 않는다)
  솔루션을 빌드해야 asmdef마다 생기는 Game.Core.csproj 같은 프로젝트까지 전부 검사된다.
- 검사를 못 하고 건너뛸 때는 이유를 사용자 화면에 남긴다(systemMessage). 조용히 통과하면
  "검사가 한 번도 안 돌았다"는 사실을 아무도 모르게 되기 때문이다.
"""
import glob
import os
import re
import shutil
import subprocess

from _common import emit, load_input, project_dir, reset_failure, stop_gate


def changed_cs(root):
    try:
        out = subprocess.run(["git", "status", "--porcelain", "--", "*.cs"], cwd=root,
                             capture_output=True, text=True, timeout=10)
        return out.returncode == 0 and out.stdout.strip() != ""
    except Exception:
        return False


def build_targets(root):
    for pattern in ("*.slnx", "*.sln"):
        found = sorted(glob.glob(os.path.join(root, pattern)))
        if found:
            return found[:1]
    # Editor 어셈블리가 런타임 어셈블리를 참조하므로 Editor 쪽 하나면 둘 다 확인된다.
    for name in ("Assembly-CSharp-Editor.csproj", "Assembly-CSharp.csproj"):
        p = os.path.join(root, name)
        if os.path.isfile(p):
            return [p]
    return sorted(glob.glob(os.path.join(root, "*.csproj")))


def skipped(reason):
    emit({"systemMessage": f"[hook] 컴파일 검사 건너뜀: {reason}"})


def main():
    data = load_input()
    root = project_dir(data)
    if not changed_cs(root):
        return
    dotnet = shutil.which("dotnet")
    if not dotnet:
        skipped("dotnet SDK를 찾지 못했다.")
    targets = build_targets(root)
    if not targets:
        skipped("루트에 .slnx/.sln/.csproj가 없다. Unity의 Preferences > External Tools > "
                "Regenerate project files로 생성할 것.")

    errors, other = set(), []
    for t in targets:
        try:
            r = subprocess.run([dotnet, "build", t, "-nologo", "-v", "q", "-clp:ErrorsOnly;NoSummary"],
                               cwd=root, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=280)
        except subprocess.TimeoutExpired:
            skipped(f"{os.path.basename(t)} 빌드가 시간 초과됐다.")
        if r.returncode == 0:
            continue
        lines = (r.stdout + r.stderr).splitlines()
        errs = {l.strip() for l in lines if re.search(r"error CS\d+", l)}
        errors |= errs
        if not errs:
            other.append(f"{os.path.basename(t)}: " + " / ".join(l.strip() for l in lines if l.strip())[:300])

    if errors:
        stop_gate(data, "compile", "[hook] C# 컴파일 에러가 있다. 끝내기 전에 고칠 것:\n" +
                  "\n".join("  " + e for e in sorted(errors)[:25]))
    reset_failure(data, "compile")
    if other:
        # 복원 실패, .slnx 미지원 SDK 등 컴파일과 무관한 실패는 막지 않고 알리기만 한다.
        skipped("빌드가 컴파일 에러 없이 실패했다(SDK 버전/패키지 복원 문제일 수 있음).\n  " + "\n  ".join(other))


if __name__ == "__main__":
    main()
