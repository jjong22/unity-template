"""PostToolUse(Write|Edit|MultiEdit): .cs 수정 후 .editorconfig 규칙 검사.

`dotnet format style --verify-no-changes` 로 해당 파일만 검사하고, 위반이 있으면 exit 2로
Claude에게 돌려보내 스스로 고치게 한다. (PostToolUse라 파일 수정 자체는 이미 끝난 상태)

건너뛰는 경우: .cs가 아님 / dotnet SDK 없음 / 파일을 포함하는 .csproj가 없음
  (Unity의 .csproj는 에디터의 External Tools 설정(VS/Rider)이 생성한다:
   Preferences > External Tools > Regenerate project files)
"""
import glob
import json
import os
import shutil
import subprocess
import tempfile

from _common import fail, load_input, project_dir, rel_posix, reset_failure


def find_csproj(root, rel):
    """Unity csproj는 <Compile Include="Assets\\...\\X.cs" /> 로 파일을 나열한다."""
    needles = (rel.replace("/", "\\"), rel)
    for proj in sorted(glob.glob(os.path.join(root, "*.csproj"))):
        try:
            text = open(proj, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        if any(f'"{n}"' in text for n in needles):
            return proj
    return None


def main():
    data = load_input()
    root = project_dir(data)
    rel = rel_posix((data.get("tool_input") or {}).get("file_path"), root)
    if not rel or not rel.endswith(".cs"):
        return
    dotnet = shutil.which("dotnet")
    proj = find_csproj(root, rel) if dotnet else None
    if not proj:
        return

    with tempfile.TemporaryDirectory() as report_dir:
        try:
            r = subprocess.run(
                [dotnet, "format", "style", proj, "--verify-no-changes", "--no-restore",
                 "--include", rel, "--report", report_dir],
                cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=110)
        except subprocess.TimeoutExpired:
            return
        if r.returncode == 0:
            reset_failure(data, "lint:" + rel)
            return

        issues = []
        rp = os.path.join(report_dir, "format-report.json")
        if os.path.isfile(rp):
            try:
                for doc in json.load(open(rp, encoding="utf-8")):
                    for c in doc.get("FileChanges", []):
                        issues.append(f"  {rel}:{c.get('LineNumber')}:{c.get('CharNumber')} "
                                      f"{c.get('DiagnosticId')} {c.get('FormatDescription')}")
            except (ValueError, OSError):
                pass
        if not issues:  # 리포트가 없으면 출력에서 경고 줄만 추린다
            issues = ["  " + l.strip() for l in (r.stdout + r.stderr).splitlines()
                      if "warning" in l or "error" in l][:20]
        if not issues:
            return  # 워크스페이스 로드 실패 등 린트와 무관한 실패는 막지 않는다

    fail(data, "lint:" + rel, "[hook] .editorconfig 코드 스타일 위반:\n" + "\n".join(issues[:20]) +
          "\n→ 위반을 고칠 것. IDE1006(네이밍)은 이름 규칙 위반이다. "
          "단, [SerializeField]/public 필드 이름을 바꾸면 인스펙터에 저장된 값이 사라지므로 "
          "`[FormerlySerializedAs(\"옛이름\")]`을 붙일 것.")


if __name__ == "__main__":
    main()
