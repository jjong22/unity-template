"""UserPromptSubmit: 사용자가 새 메시지를 보내면 실패 카운터를 초기화한다.

사용자가 질문에 답했다면 그 답을 바탕으로 다시 3번까지 시도할 수 있어야 하기 때문이다.
"""
from _common import load_input, reset_all_failures

if __name__ == "__main__":
    reset_all_failures(load_input())
