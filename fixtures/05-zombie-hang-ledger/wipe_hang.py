#!/usr/bin/env python3
"""wipe_hang.py —— 故障注入：专打 zh_hang 缺行。

收割路径禁止物理删除挂账行；本脚本是测试用 chaos 工具，故意直连 sqlite 删行，
模拟「树上已是僵尸可收割入口，却找不到挂账」的现场，随后可选尝试收割，
验证收尸闸吐 HANG_REQUIRED 且不发收号。

用法（在任意目录均可，建议 python -I 运行）：
  python -I wipe_hang.py --db <库路径> --pid 501 [--try-reap 501]
  python -I wipe_hang.py --db <库路径> --all [--try-reap 501]

不传 --db 时默认 backend/data/收尸湾.db。
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_BACKEND = _HERE.parent.parent / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

默认库 = _BACKEND / "data" / "收尸湾.db"


def 直删(库: Path, pid: str | None, 全清: bool) -> int:
    c = sqlite3.connect(str(库))
    try:
        if 全清:
            cur = c.execute("DELETE FROM zh_hang")
        else:
            if not pid:
                raise SystemExit("必须给 --pid 或 --all")
            cur = c.execute("DELETE FROM zh_hang WHERE 进程号=?", (pid,))
        c.commit()
        return cur.rowcount
    finally:
        c.close()


def 尝试收割(库: Path, pid: str) -> None:
    import os

    os.environ["数据目录"] = str(库.parent)
    from app.db import 连接
    from app.modules import 僵尸挂账, 进程信号收尸

    c = 连接()
    try:
        before = c.execute("SELECT COUNT(*) n FROM 收尸账").fetchone()["n"]
        try:
            进程信号收尸.收割僵尸(c, pid)
        except 僵尸挂账.缺挂账 as e:
            after = c.execute("SELECT COUNT(*) n FROM 收尸账").fetchone()["n"]
            assert e.码 == "HANG_REQUIRED", "缺证错误码必须是 HANG_REQUIRED"
            assert "HANG_REQUIRED" in str(e) and any("一" <= ch <= "鿿" for ch in str(e)), (
                "HANG_REQUIRED 文案必须含中文"
            )
            assert before == after, "缺证时禁止发收号"
            print(f"[符合预期] 收割 {pid} 被拒：{e}；收尸账行数 {before}->{after}（未发收号）")
            return
        raise SystemExit(f"[破防] 缺挂账行的僵尸 {pid} 竟走进收割成功路径")
    finally:
        c.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="故障注入：删除 zh_hang 挂账行")
    ap.add_argument("--db", default=str(默认库))
    ap.add_argument("--pid", default=None)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--try-reap", default=None, help="删行后尝试收割该进程号，验证 HANG_REQUIRED")
    args = ap.parse_args()

    库 = Path(args.db)
    if not 库.exists():
        raise SystemExit(f"库不存在：{库}")
    n = 直删(库, args.pid, args.all)
    目标 = "全部" if args.all else args.pid
    print(f"[注入] 已从 zh_hang 物理删除 {n} 行（目标={目标}）；库={库}")
    if args.try_reap:
        尝试收割(库, args.try_reap)


if __name__ == "__main__":
    main()
