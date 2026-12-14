"""找出程式裡的四段防護、把指定的防護整段註解掉（模擬上課時手動註解）。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

START = re.compile(r"^\s*# ==== 防護 (\d)：(.+?)　開始 ====\s*$")
END = re.compile(r"^\s*# ==== 防護 (\d) 結束 ====\s*$")


@dataclass(frozen=True)
class Guard:
    number: int
    name: str
    path: Path
    start_line: int  # 1 起算，「開始」那行
    end_line: int  # 1 起算，「結束」那行


def find_guards(package_dir: Path) -> list[Guard]:
    guards: list[Guard] = []
    for path in sorted(package_dir.rglob("*.py")):
        lines = path.read_text(encoding="utf-8").splitlines()
        open_guard: tuple[int, str, int] | None = None
        for index, line in enumerate(lines, start=1):
            if match := START.match(line):
                assert open_guard is None, f"{path}:{index} 防護段不能巢狀"
                open_guard = (int(match.group(1)), match.group(2), index)
            elif match := END.match(line):
                assert open_guard and open_guard[0] == int(match.group(1)), f"{path}:{index} 結束標記對不上"
                guards.append(Guard(open_guard[0], open_guard[1], path, open_guard[2], index))
                open_guard = None
        assert open_guard is None, f"{path} 防護 {open_guard} 沒有結束標記"
    return sorted(guards, key=lambda g: g.number)


def comment_out(guard: Guard) -> None:
    """把「開始」到「結束」之間的每一行前面加上 #（跟在編輯器裡選取後按 Ctrl+/ 一樣）。"""
    lines = guard.path.read_text(encoding="utf-8").splitlines(keepends=True)
    for index in range(guard.start_line, guard.end_line - 1):
        line = lines[index]
        indent = len(line) - len(line.lstrip())
        lines[index] = line[:indent] + "# " + line[indent:]
    guard.path.write_text("".join(lines), encoding="utf-8")
