"""guard_bash.py 파싱 회귀 테스트.

실행: python3 .claude/hooks/test_guard_bash.py
가짜 Unity 프로젝트를 임시 폴더에 만들고, 훅을 실제로 실행해 종료 코드를 확인한다.
(exit 2 = 차단, exit 0 = 통과)
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCK, PASS = 2, 0

# (이름, 명령, 기대 종료 코드)
CASES = [
    # 브랜치 규칙 (테스트는 develop 브랜치에서 실행된다)
    ("push 보호 브랜치", "git push origin main", BLOCK),
    ("push HEAD:main", "git push origin HEAD:main", BLOCK),
    ("push refs/heads/main", "git push origin refs/heads/main", BLOCK),
    ("push develop", "git push origin develop", BLOCK),
    ("맨 push (develop 위)", "git push", BLOCK),
    ("force push", "git push --force origin feature/a", BLOCK),
    ("+refspec", "git push origin +feature/a", BLOCK),
    ("--all", "git push --all origin", BLOCK),
    ("규칙 밖 브랜치 이름", "git push origin jump", BLOCK),
    ("push feature/*", "git push -u origin feature/jump", PASS),
    ("push fix/*", "git push --set-upstream origin fix/crash", PASS),
    ("push -o 옵션 값", "git push -o ci.skip origin feature/a", PASS),
    ("--tags", "git push --tags", PASS),
    ("develop 위 commit", 'git commit -m "x"', BLOCK),
    ("develop 위 merge", "git merge feature/a", BLOCK),
    ("main에서 브랜치 생성", "git switch -c feature/q main", BLOCK),
    ("develop에서 브랜치 생성", "git switch -c feature/q", PASS),
    ("브랜치 생성 후 commit", 'git switch -c feature/q && git commit -m "x"', PASS),
    ("git branch 목록", "git branch -a", PASS),
    ("파일 checkout", "git checkout -- Assets/_Project/A.cs", PASS),

    # 리다이렉션·파이프를 인자로 오인하지 않는다 (실제 버그 제보)
    ("리다이렉션 + 파이프", 'N="/c/x" && cp a.png "$N/b.png" && '
        "git push -q -u origin feature/jumpmap-prototype 2>&1 | tail -2", PASS),
    (">/dev/null 2>&1", "git push origin feature/x >/dev/null 2>&1", PASS),
    ("&> 파일", "git push origin feature/x &> log.txt", PASS),
    ("2>파일 뒤 다음 명령", "git push origin feature/x 2>err.log; git push origin main", BLOCK),
    ("파이프 뒤 보호 브랜치", "git push origin develop 2>&1 | tail", BLOCK),

    # 따옴표 안의 글자는 명령이 아니다
    ("커밋 메시지 안의 연산자", 'git switch -c feature/m && git commit -m "a | b && c > d"', PASS),
    ("주석 안의 main", "git push origin feature/x # later push to main", PASS),
    ("작은따옴표 안의 치환", "echo '$(git push origin main)'", PASS),
    ("heredoc 본문", 'git switch -c feature/h && git commit -m "$(cat <<\'EOF\'\n'
        "git push origin main\nEOF\n)\"", PASS),
    ("heredoc <<- 본문", "cat <<-EOT\n  mv Assets/a.cs x\n  EOT", PASS),
    ("따옴표 안의 괄호", 'VAR="a(b)c" && git push origin feature/x', PASS),

    # 큰따옴표 안의 명령 치환도 실제로 실행되므로 검사한다
    ("\"$( )\" 안의 push", 'printf "%s\\n" "$(git push origin main)"', BLOCK),
    ("\"` `\" 안의 push", 'echo "`git push origin main`"', BLOCK),
    ("따옴표 밖 백틱", "echo `git push origin main`", BLOCK),
    ("중첩 치환", 'echo "a $(echo "b $(git push origin main)")"', BLOCK),
    ("치환 안의 mv", 'echo "$(mv Assets/_Project/A.cs Assets/_Project/B.cs)"', BLOCK),
    ("무해한 치환", 'echo "rev: $(git rev-parse HEAD)" > out.txt', PASS),
    ("서브셸", "(cd . && git push origin main)", BLOCK),

    # .meta 동반 이동·삭제
    ("mv에 .meta 누락", "mv Assets/_Project/A.cs Assets/_Project/B.cs", BLOCK),
    ("rm에 .meta 누락", "rm Assets/_Project/A.cs", BLOCK),
    (".meta 복사", "cp Assets/_Project/A.cs.meta Assets/_Project/B.cs.meta", BLOCK),
    ("git mv에 .meta 동반", "git mv Assets/_Project/A.cs Assets/_Project/B.cs && "
        "git mv Assets/_Project/A.cs.meta Assets/_Project/B.cs.meta", PASS),
    ("폴더 이동에 .meta 동반", "git mv Assets/_Project Assets/Game; "
        "git mv Assets/_Project.meta Assets/Game.meta", PASS),
    ("Assets 밖 이동", "mv docs/small.md docs/s.md", PASS),
    ("에셋만 복사", "cp Assets/_Project/A.cs Assets/_Project/C.cs", PASS),

    # 큰 문서 통째 읽기
    ("cat 큰 문서", "cat docs/big.md", BLOCK),
    ("head -n 1000", "head -n 1000 docs/big.md", BLOCK),
    ("head 기본(10줄)", "head docs/big.md", PASS),
    ("cat 작은 문서", "cat docs/small.md", PASS),
    ("grep", "grep -n 42 docs/big.md | head -20", PASS),
    ("cat | grep (출력이 파이프)", "cat docs/big.md | grep 42", PASS),
    ("cat > 파일", "cat docs/big.md > /tmp/out.txt", PASS),
]


def make_project(root):
    os.makedirs(os.path.join(root, "Assets", "_Project"))
    os.makedirs(os.path.join(root, "docs"))
    for rel, text in (
        ("Assets/_Project/A.cs", "class A {}\n"),
        ("Assets/_Project/A.cs.meta", "guid: 0\n"),
        ("Assets/_Project.meta", "guid: 1\n"),
        ("docs/big.md", "".join(f"line {i}\n" for i in range(800))),
        ("docs/small.md", "hello\n"),
    ):
        with open(os.path.join(root, rel), "w", encoding="utf-8") as f:
            f.write(text)
    git = ["git", "-c", "user.email=t@t", "-c", "user.name=t", "-C", root]
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "init"],
                 ["switch", "-q", "-c", "develop"]):
        subprocess.run(git + args, check=True, capture_output=True)


def run_hook(root, command, session):
    payload = json.dumps({"session_id": session, "tool_name": "Bash",
                          "cwd": root, "tool_input": {"command": command}})
    r = subprocess.run([sys.executable, os.path.join(HERE, "guard_bash.py")],
                       input=payload.encode("utf-8"), capture_output=True,
                       cwd=root, env={**os.environ, "CLAUDE_PROJECT_DIR": root,
                                      "PYTHONPATH": HERE})
    return r.returncode, r.stderr.decode("utf-8", "replace").strip()


def main():
    failed = []
    with tempfile.TemporaryDirectory() as root:
        make_project(root)
        for n, (name, command, expected) in enumerate(CASES):
            # 세션 id를 매번 바꿔 실패 카운터(3회째 질문)가 결과에 섞이지 않게 한다
            code, err = run_hook(root, command, f"test-{n}")
            ok = code == expected
            if not ok:
                failed.append((name, expected, code, err.splitlines()[:1]))
            print(f"{'ok  ' if ok else 'FAIL'} {name}")
    print(f"\n{len(CASES) - len(failed)}/{len(CASES)} 통과")
    for name, expected, code, err in failed:
        print(f"  {name}: 기대 exit={expected}, 실제 exit={code} {err}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
