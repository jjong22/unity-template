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
- 새 .cs 감지: Unity의 .csproj는 <Compile Include="..."/>로 파일을 하나하나 나열하고, 에디터가
  에셋을 리프레시할 때만 갱신된다. 그래서 Claude가 방금 만든 .cs는 dotnet build에 아예 포함되지 않아
  에러가 있어도 '통과'로 보인다. 바뀐/새 .cs가 어떤 .csproj에도 없으면 빌드 결과를 믿지 않고,
  Unity 에디터(UnityMCP)로 리프레시·컴파일한 뒤 Console 에러를 확인하라고 돌려보낸다.
  (실패 카운터를 공유하므로 3번째에는 사용자에게 질문하고, 그 뒤로는 종료를 허용한다.)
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
    """git 기준으로 수정·추가된 .cs 목록(삭제 제외, 프로젝트 기준 상대경로).

    -z: NUL 구분 + 따옴표/이스케이프 없음. 기본 출력은 core.quotepath 때문에 한글 경로가
    "\\355\\225..." 처럼 8진 이스케이프되어 csproj 경로와 비교할 수 없다.
    """
    try:
        out = subprocess.run(["git", "-c", "core.quotepath=false", "status", "--porcelain", "-z", "-uall",
                              "--", "*.cs"], cwd=root, capture_output=True, timeout=10)
    except Exception:
        return []
    if out.returncode != 0:
        return []
    entries = out.stdout.decode("utf-8", errors="replace").split("\0")
    files, i = [], 0
    while i < len(entries):
        e = entries[i]
        i += 1
        if len(e) < 4:
            continue
        status, path = e[:2], e[3:]
        if status[0] in "RC":  # -z에서 rename/copy는 '새경로\0옛경로' 순서라 옛경로를 건너뛴다
            i += 1
        if "D" in status:
            continue
        files.append(path.replace("\\", "/"))
    return files


def unity_compiles(rel):
    """Unity가 컴파일하는 경로인가: Assets/ 또는 Packages/ 아래, 숨김(.x)·물결표(x~) 폴더 제외."""
    parts = rel.split("/")
    return parts[0] in ("Assets", "Packages") and not any(
        p.startswith(".") or p.endswith("~") for p in parts[:-1])


def csproj_files(root):
    """모든 .csproj의 <Compile Include>에 나열된 파일 집합. Include가 하나도 없으면(glob 방식) None."""
    listed, any_include = set(), False
    for proj in glob.glob(os.path.join(root, "*.csproj")):
        try:
            text = open(proj, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for inc in re.findall(r'<Compile\s+Include="([^"]+)"', text):
            any_include = True
            p = inc.replace("\\", "/")
            if os.path.isabs(p):
                try:
                    p = os.path.relpath(p, root).replace("\\", "/")
                except ValueError:
                    continue
            listed.add(p.lower())  # Windows는 대소문자 무시
    return listed if any_include else None


def check_stale_csproj(data, root, changed):
    listed = csproj_files(root)
    if listed is None:
        return
    missing = [f for f in changed if unity_compiles(f) and f.lower() not in listed]
    if not missing:
        reset_failure(data, "compile:new-cs")
        return
    shown = "\n".join("  " + f for f in missing[:15])
    stop_gate(data, "compile:new-cs",
              "[hook] 아직 .csproj에 없는 .cs가 있다. dotnet build는 이 파일을 컴파일하지 않으므로 빌드 성공을 믿을 수 없다:\n"
              + shown +
              "\n→ UnityMCP로 에디터에서 에셋 리프레시(스크립트 재컴파일)를 실행하고, 컴파일이 끝나면 Console의 "
              "에러/경고를 읽어 확인한 뒤 고칠 것. 리프레시하면 Unity가 .csproj를 다시 만들어 이 검사도 통과한다.\n"
              "→ Unity 에디터가 꺼져 있거나 UnityMCP를 쓸 수 없으면, 새 파일의 컴파일을 확인하지 못했다고 "
              "사용자에게 알리고 끝낼 것.\n"
              "(리프레시 후에도 반복되면 Preferences > External Tools에서 외부 에디터(VS/Rider)가 설정돼 있는지 확인)")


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
    changed = changed_cs(root)
    if not changed:
        return
    # 새 .cs 검사는 dotnet 없이도 의미가 있으므로 먼저 한다.
    check_stale_csproj(data, root, changed)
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
