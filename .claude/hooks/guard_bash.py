"""PreToolUse(Bash) 가드.

1. 브랜치 규칙: main/master/develop은 보호 브랜치다.
   - 보호 브랜치 위에서 git commit / merge / cherry-pick 차단
   - 보호 브랜치로의 push, force push 차단 (작업 브랜치 push만 허용)
   - 작업 브랜치는 develop에서 만들 것: main/master에서 새 브랜치를 만들면 차단
   → 흐름: develop에서 feature/xxx 생성 → 커밋 → feature/xxx push → GitHub PR로 develop에 병합
2. Assets/ 아래 mv/rm/cp: .meta를 함께 다루지 않으면 차단 (GUID 깨짐 방지)
3. cat/less/head 등으로 큰 문서를 통째로 읽는 우회 차단

주의: 이 훅은 '실수 방지용'이다. 문자열 파싱이라 eval, 스크립트 파일, 별칭 등으로 우회할 수 있다.
진짜 방어선은 GitHub branch protection(또는 Rulesets)이다.
"""
import fnmatch
import os
import re
import subprocess

from _common import MAX_DOC_LINES, abs_path, fail, is_big_doc, load_input

PROTECTED_BRANCHES = {"main", "master", "develop"}
BASE_BRANCH = "develop"               # 작업 브랜치를 만들 기준 브랜치
FORBIDDEN_BASES = {"main", "master"}  # 여기서 작업 브랜치를 만들면 차단
# 작업 브랜치 이름 규칙(fnmatch 패턴). 빈 리스트로 두면 보호 브랜치가 아닌 모든 이름 허용.
WORK_BRANCH_PATTERNS = ["feature/*", "fix/*"]

PREFIX_SKIP = {"sudo", "command", "env", "time", "nohup", "exec"}
DATA = {}
VIRTUAL_BRANCH = {}  # `git switch -c x && git commit` 처럼 한 명령 안에서 브랜치가 바뀌는 경우 추적


def deny(key, msg):
    fail(DATA, key, msg)


# ---------- 셸 명령 토크나이저 ----------
# 정규식으로 `&&`, `|`만 잘라서 shlex.split 하면 `2>&1`, `>/dev/null` 같은 리다이렉션이 인자로 남는다.
# (실제 버그: `git push -u origin feature/x 2>&1 | tail -2` 에서 `2>&1`을 브랜치 이름으로 판정)
# 그래서 bash 문법 중 필요한 만큼만 직접 구현한다:
#   - 따옴표('...', "...")와 백슬래시: 안쪽의 | ; & > 는 연산자가 아니라 글자
#   - 명령 구분자: && || ; | & 줄바꿈 ( ) → 여기서 명령(segment)을 나눈다
#   - 리다이렉션: [fd]> >> < >& <& &> &>> <<< << <> >| → 연산자와 그 대상(파일/fd)을 버린다
#   - 주석: 단어 시작의 # 부터 줄 끝까지
SEPARATORS = ("&&", "||", ";;", "|&", ";", "|", "&", "\n", "(", ")")
REDIRECT_RE = re.compile(r"&>>|&>|>>|>&|<&|<<<|<<-|<<|<>|>\||>|<")


def close_paren(cmd, i):
    """cmd[i]가 `$(`의 `(`일 때, 짝이 되는 `)`의 위치. 따옴표 안의 괄호는 세지 않는다."""
    depth, n = 0, len(cmd)
    while i < n:
        c = cmd[i]
        if c == "\\":
            i += 2
            continue
        if c in "'\"":
            j = cmd.find(c, i + 1)
            i = n if j < 0 else j + 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return n


def skip_heredoc(cmd, i, dash):
    """`<<DELIM` 뒤의 구분자와 본문을 건너뛴 위치를 돌려준다.

    본문은 명령이 아니라 데이터다. 건너뛰지 않으면 커밋 메시지 heredoc 안의
    `git push origin main` 같은 글자가 명령으로 오인된다.
    """
    n = len(cmd)
    while i < n and cmd[i] in " \t":
        i += 1
    j, delim = i, []
    while j < n and cmd[j] not in " \t\n;|&":
        if cmd[j] in "'\"":
            k = cmd.find(cmd[j], j + 1)
            k = n if k < 0 else k
            delim.append(cmd[j + 1:k])
            j = k + 1
        else:
            delim.append(cmd[j])
            j += 1
    name = "".join(delim)
    if not name:
        return j
    nl = cmd.find("\n", j)
    if nl < 0:
        return n
    for line in cmd[nl + 1:].split("\n"):
        nl += 1 + len(line)
        if (line.strip() if dash else line) == name:
            break
    return min(nl, n)  # 줄바꿈 자체는 남겨 둬야 다음 명령이 따로 분리된다


def tokenize(cmd):
    """명령 문자열 → [(토큰 리스트, stdout이 화면 대신 파일/파이프로 가는가), ...]"""
    segs, cur = [[]], None
    nested = []  # 큰따옴표 안의 명령 치환 `"$(...)"`, "`...`" → 따로 재귀 검사한다
    quiet = set()  # stdout이 리다이렉트/파이프된 명령의 인덱스
    drop_next = False  # 리다이렉션 대상 단어를 버릴 차례인가
    i, n = 0, len(cmd)

    def end_word():
        nonlocal cur, drop_next
        if cur is not None:
            if drop_next:
                drop_next = False
            else:
                segs[-1].append(cur)
            cur = None

    while i < n:
        c = cmd[i]
        if c in " \t":
            end_word()
            i += 1
        elif c == "#" and cur is None:
            while i < n and cmd[i] != "\n":
                i += 1
        elif c == "\\":
            if i + 1 < n and cmd[i + 1] != "\n":
                cur = (cur or "") + cmd[i + 1]
            i += 2
        elif c == "'":
            j = cmd.find("'", i + 1)
            j = n if j < 0 else j
            cur = (cur or "") + cmd[i + 1:j]
            i = j + 1
        elif c == '"':
            # 큰따옴표 안에서도 $(...) 와 `...` 는 실제로 실행된다.
            # 예: printf '%s' "$(git push origin main)" → 안쪽 git push도 검사해야 한다.
            # (작은따옴표 안은 치환되지 않으므로 위 분기에서 글자로만 다룬다)
            buf, i = [], i + 1
            while i < n and cmd[i] != '"':
                if cmd[i] == "\\" and i + 1 < n and cmd[i + 1] in '"\\$`':
                    i += 1
                    buf.append(cmd[i])
                    i += 1
                elif cmd.startswith("$(", i):
                    j = close_paren(cmd, i + 1)
                    nested.append(cmd[i + 2:j])
                    i = j + 1
                elif cmd[i] == "`":
                    j = cmd.find("`", i + 1)
                    j = n if j < 0 else j
                    nested.append(cmd[i + 1:j])
                    i = j + 1
                else:
                    buf.append(cmd[i])
                    i += 1
            cur = (cur or "") + "".join(buf)
            i += 1
        elif c == "`":  # 따옴표 밖의 백틱 치환
            j = cmd.find("`", i + 1)
            j = n if j < 0 else j
            nested.append(cmd[i + 1:j])
            end_word()
            i = j + 1
        elif (c in "<>" or cmd.startswith("&>", i)) and (m := REDIRECT_RE.match(cmd, i)):
            fd = None
            if cur is not None and cur.isdigit():  # `2>`의 2는 fd 번호
                fd, cur = cur, None
            end_word()
            if m.group(0) in (">", ">>", ">|", "&>", "&>>") and fd in (None, "1"):
                quiet.add(len(segs) - 1)
            if m.group(0) in ("<<", "<<-"):  # heredoc 본문은 데이터이므로 통째로 건너뛴다
                i = skip_heredoc(cmd, m.end(), m.group(0) == "<<-")
                continue
            i = m.end()
            # `>&1`, `>&-` 처럼 붙어 있는 대상도 다음 단어로 읽혀 버려진다
            drop_next = True
        else:
            op = next((o for o in SEPARATORS if cmd.startswith(o, i)), None)
            if op:
                if op == "(" and cur and cur.endswith("$"):  # $( ... ) 명령 치환
                    cur = cur[:-1] or None
                end_word()
                drop_next = False
                if op in ("|", "|&"):
                    quiet.add(len(segs) - 1)
                if segs[-1]:
                    segs.append([])
                i += len(op)
            else:
                cur = (cur or "") + c
                i += 1
    end_word()
    out = [(s, idx in quiet) for idx, s in enumerate(segs) if s]
    for inner in nested:
        out.extend(tokenize(inner))
    return out


def segments(cmd):
    for toks, quiet in tokenize(cmd):
        # 앞쪽의 VAR=val, sudo 등 제거
        while toks and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0]) or toks[0] in PREFIX_SKIP):
            toks = toks[1:]
        if toks:
            yield toks, quiet


def norm(p):
    return p.replace("\\", "/")


# ---------- 1. 브랜치 규칙 ----------

def parse_git(toks):
    """git [-C dir] [-c k=v] <sub> args... → (sub, args, dir)"""
    i, cdir = 1, None
    while i < len(toks) and toks[i].startswith("-"):
        if toks[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            if toks[i] == "-C" and i + 1 < len(toks):
                cdir = toks[i + 1]
            i += 2
        else:
            i += 1
    return (toks[i] if i < len(toks) else None), toks[i + 1:], cdir


def current_branch(cwd):
    if cwd in VIRTUAL_BRANCH:
        return VIRTUAL_BRANCH[cwd]
    try:
        out = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd,
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except Exception:
        return None


NEW_BRANCH_HINT = (f"→ `git switch {BASE_BRANCH} && git pull && git switch -c feature/<작업이름>`으로 "
                   "작업 브랜치를 만들 것. 아직 커밋하지 않은 변경은 새 브랜치로 그대로 따라온다.")


def check_branch_name(name):
    if WORK_BRANCH_PATTERNS and not any(fnmatch.fnmatch(name, p) for p in WORK_BRANCH_PATTERNS):
        deny("branch:name", f"[hook] 브랜치 `{name}`은 작업 브랜치 이름 규칙({', '.join(WORK_BRANCH_PATTERNS)})에 "
                            "맞지 않는다. 예: feature/player-jump, fix/null-ref-on-load")


def check_commit_on_protected(sub, cwd):
    br = current_branch(cwd)
    if br in PROTECTED_BRANCHES:
        what = {"commit": "커밋", "merge": "병합", "cherry-pick": "cherry-pick"}[sub]
        deny(f"{sub}:protected",
             f"[hook] 보호 브랜치 `{br}`에 직접 {what} 금지. 작업은 {BASE_BRANCH}에서 갈라진 브랜치에서 하고, "
             f"{BASE_BRANCH}에는 GitHub PR로만 병합한다.\n" + NEW_BRANCH_HINT)


def check_new_branch(sub, args, cwd):
    """git switch -c X [start] / git checkout -b X [start] / git branch X [start]"""
    create_flags = {"switch": ("-c", "-C", "--create", "--force-create"),
                    "checkout": ("-b", "-B"), "branch": ()}[sub]
    pos = [a for a in args if not a.startswith("-")]
    if sub == "branch":
        if not pos or any(a.startswith("-") for a in args):
            return  # `git branch`, `git branch -d x` 등은 목록/삭제
    elif not any(a in create_flags for a in args):
        return
    if not pos:
        return
    name = pos[0]
    start = pos[1] if len(pos) > 1 else current_branch(cwd) or ""
    start = start.replace("origin/", "")
    if start in FORBIDDEN_BASES:
        deny("branch:base", f"[hook] `{name}`을 `{start}`에서 만들지 말 것. 작업 브랜치는 {BASE_BRANCH}에서 갈라진다.\n"
                            f"→ `git switch -c {name} {BASE_BRANCH}`")
    check_branch_name(name)


def check_push(args, cwd):
    opts_with_value = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
    positional, skip, tags_only = [], False, False
    for a in args:
        if skip:
            skip = False
            continue
        if a in ("-f", "--force") or a.startswith("--force-with-lease") or a == "--force-if-includes":
            deny("push:force", f"[hook] force push 금지: `{a}`. 히스토리를 덮어쓰면 팀원 작업이 사라질 수 있다. "
                               "충돌은 rebase/merge로 해결하고 일반 push를 사용할 것.")
        if a in ("--all", "--mirror"):
            deny("push:all", f"[hook] `{a}` 금지: 보호 브랜치까지 push된다. 브랜치를 명시할 것.")
        if a in ("--tags", "--follow-tags"):
            tags_only = True
        if a in opts_with_value:
            skip = True
            continue
        if a.startswith("-"):
            continue
        positional.append(a)

    refspecs = positional[1:]  # positional[0]은 remote
    targets = []
    if not refspecs:
        if tags_only:
            return
        br = current_branch(cwd)
        if not br or br == "HEAD":
            deny("push:detached", "[hook] 현재 브랜치를 알 수 없는 상태(detached HEAD 등)에서 맨 `git push` 금지. "
                                  "`git push -u origin feature/xxx`처럼 대상을 명시할 것.")
        targets.append(br)
    for spec in refspecs:
        if spec.startswith("+"):
            deny("push:force", f"[hook] `+` refspec(`{spec}`)은 force push다. 금지.")
        src, _, dst = spec.partition(":")
        dst = dst or src
        if dst == "HEAD":
            dst = current_branch(cwd) or "HEAD"
        targets.append(dst.replace("refs/heads/", ""))

    for t in targets:
        if t in PROTECTED_BRANCHES:
            deny("push:protected",
                 f"[hook] 보호 브랜치 `{t}`로의 push 금지. 작업 브랜치를 push하고 GitHub에서 "
                 f"{BASE_BRANCH} 대상 PR을 만들 것. (실제 보호는 GitHub branch protection이 담당한다.)")
        check_branch_name(t)


# ---------- 2. Assets/ 파일 이동·삭제·복사와 .meta ----------

def check_assets_move(prog, args, full_cmd):
    paths = [norm(a).rstrip("/") for a in args if not a.startswith("-")]
    if not any(p.startswith("Assets/") or "/Assets/" in p for p in paths):
        return

    if prog in ("cp", "copy"):
        if any(p.endswith(".meta") for p in paths):
            deny("assets:cp-meta", "[hook] .meta 파일 복사 금지: 같은 GUID가 두 개가 되어 참조가 꼬인다. "
                                   "에셋만 복사하면 Unity가 새 GUID로 .meta를 만든다.")
        return
    if prog not in ("mv", "git mv", "rm", "git rm"):
        return

    # mv는 마지막 인자가 목적지이므로 원본만, rm은 전부 검사.
    # 각 원본의 짝 `<원본>.meta`가 명령 전체(&& 로 이어진 다음 명령 포함) 어딘가에 있어야 한다.
    sources = paths[:-1] if prog.endswith("mv") else paths
    cmd = norm(full_cmd)
    lacking = [p for p in sources if not p.endswith(".meta")
               and (p.startswith("Assets/") or "/Assets/" in p) and p + ".meta" not in cmd]
    if not lacking:
        return
    if prog.endswith("mv"):
        deny("assets:mv", f"[hook] Assets/ 이동/이름변경에 .meta가 빠졌다: {', '.join(lacking)}\n"
                          ".meta에는 GUID가 있어서 에셋만 옮기면 씬/프리팹의 참조가 끊긴다(Missing Script 등).\n"
                          "→ `git mv A.cs B.cs && git mv A.cs.meta B.cs.meta` 처럼 .meta도 같이 옮길 것. "
                          "폴더라면 `폴더.meta`도 같이. 이동 이력이 남도록 mv 대신 git mv를 쓸 것.")
    deny("assets:rm", f"[hook] Assets/ 삭제에 .meta가 빠졌다: {', '.join(lacking)}\n"
                      "→ `git rm X.cs X.cs.meta`처럼 .meta도 같이 지울 것(폴더면 `폴더.meta`도). "
                      "안 그러면 고아 .meta가 남는다.")


# ---------- 3. 큰 문서 통째로 읽기 우회 ----------

def head_tail_count(args):
    n = 10
    for i, a in enumerate(args):
        m = re.match(r"^-n?(\d+)$", a) or re.match(r"^--lines=(\d+)$", a)
        if m:
            n = int(m.group(1))
        elif a == "-n" and i + 1 < len(args) and args[i + 1].lstrip("+-").isdigit():
            n = int(args[i + 1].lstrip("+-"))
    return n


def check_big_read(prog, args, cwd):
    if prog in ("head", "tail"):
        if head_tail_count(args) <= MAX_DOC_LINES:
            return
    elif prog not in ("cat", "less", "more", "bat", "type", "nl"):
        return
    for a in args:
        if a.startswith("-") or a.isdigit():
            continue
        big, _ = is_big_doc(abs_path(a, cwd))
        if big:
            deny("read:big", f"[hook] `{prog} {a}`: {MAX_DOC_LINES}줄이 넘는 문서를 통째로 출력하지 말 것(컨텍스트 낭비).\n"
                             f"→ `grep -n 키워드 {a}`로 위치를 찾고, Read 도구의 offset/limit 또는 "
                             f"`sed -n '100,200p' {a}`로 필요한 범위만 읽을 것.")


def main():
    DATA.update(load_input())
    cmd = (DATA.get("tool_input") or {}).get("command") or ""
    cwd = DATA.get("cwd") or os.getcwd()

    for toks, quiet in segments(cmd):
        prog = os.path.basename(toks[0])
        if prog == "git":
            sub, args, cdir = parse_git(toks)
            gcwd = abs_path(cdir, cwd) if cdir else cwd
            if sub == "push":
                check_push(args, gcwd)
            elif sub in ("commit", "merge", "cherry-pick"):
                check_commit_on_protected(sub, gcwd)
            elif sub in ("switch", "checkout", "branch"):
                check_new_branch(sub, args, gcwd)
                pos = [a for a in args if not a.startswith("-")]
                if pos and (sub == "switch" or any(a in ("-b", "-B") for a in args)):
                    VIRTUAL_BRANCH[gcwd] = pos[0]
            elif sub in ("mv", "rm"):
                check_assets_move("git " + sub, args, cmd)
        else:
            check_assets_move(prog, toks[1:], cmd)
            if not quiet:  # `cat big.md | grep x`, `cat big.md > out` 은 컨텍스트로 안 들어온다
                check_big_read(prog, toks[1:], cwd)


if __name__ == "__main__":
    main()
