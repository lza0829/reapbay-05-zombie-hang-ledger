#!/usr/bin/env python3
"""hang_prewrite.py —— 运行态不得预写挂账。

覆盖：
1. 模块路径：运行态进程调 僵尸挂账.写挂账 必须被 zh_hang 的 BEFORE INSERT 触发器拒；
2. 原生 SQL 路径：绕过模块直接 INSERT，触发器同样 ABORT；
3. 合法路径：同票退出（先切僵尸再落行）成功，且同 pid 二次插入被 UNIQUE 钉死；
4. 预写失败后挂账表必须为空、进程仍在运行态（无幽灵僵尸）。

用法：python -I hang_prewrite.py
"""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent.parent / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))


def main() -> None:
    os.environ["数据目录"] = tempfile.mkdtemp(prefix="reapbay-prewrite-")
    from app import seed
    from app.db import 连接
    from app.modules import 僵尸挂账, 进程信号收尸

    seed.初始化库()
    c = 连接()
    进程信号收尸.演示复位(c)
    进程信号收尸.登记进程(c, "601", "预写试样", "1")

    # 1) 模块路径：运行态预写必拒
    try:
        僵尸挂账.写挂账(c, "601", "EX-NEVER")
    except 僵尸挂账.挂账异常 as e:
        assert "运行态" in str(e), f"提示须点明运行态预写：{e}"
        print(f"[符合预期] 模块路径预写被拒：{e}")
    else:
        raise SystemExit("[破防] 运行态进程竟能通过模块预写挂账")
    if c.in_transaction:
        c.rollback()

    # 2) 原生 SQL 路径：BEFORE INSERT 触发器仍须 ABORT
    try:
        c.execute(
            "INSERT INTO zh_hang(挂账号,进程号,退出账号,挂账哈希,hung_at,挂账时) "
            "VALUES('ZH-RAW','601','EX-RAW','x',0,'1970-01-01T00:00:00Z')"
        )
    except sqlite3.IntegrityError as e:
        assert "运行态" in str(e)
        print(f"[符合预期] 原生 SQL 预写被触发器 ABORT：{e}")
    else:
        raise SystemExit("[破防] BEFORE INSERT 触发器未拦住原生预写")
    if c.in_transaction:
        c.rollback()

    # 3) 预写失败后：无挂账行、进程仍运行
    n = c.execute("SELECT COUNT(*) n FROM zh_hang WHERE 进程号='601'").fetchone()["n"]
    态 = c.execute("SELECT 态 FROM 进程树 WHERE 进程号='601'").fetchone()["态"]
    assert n == 0 and 态 == "运行", f"预写失败后须无痕，实际 挂账={n} 态={态}"
    print("[符合预期] 预写失败无痕：zh_hang 空、进程树态=运行")

    # 4) 合法退出同票落行成功
    out = 进程信号收尸.标记退出(c, "601", 0)
    row = c.execute("SELECT * FROM zh_hang WHERE 进程号='601'").fetchone()
    assert row is not None and row["退出账号"] == out["账号"]
    assert isinstance(row["hung_at"], int) and row["hung_at"] > 1_000_000_000_000_000_000
    print(f"[符合预期] 退出同票落挂账：挂账号={row['挂账号']} hung_at={row['hung_at']}(纳秒)")

    # 5) 同 pid 二次插入：UNIQUE 钉死
    try:
        僵尸挂账.写挂账(c, "601", "EX-DUP")
    except 僵尸挂账.挂账异常 as e:
        assert "二次插入" in str(e) or "UNIQUE" in str(e).upper()
        print(f"[符合预期] 同 pid 二次插入被 UNIQUE 拒：{e}")
    else:
        raise SystemExit("[破防] zh_hang 允许同 pid 二次插入")
    if c.in_transaction:
        c.rollback()
    assert c.execute("SELECT COUNT(*) n FROM zh_hang WHERE 进程号='601'").fetchone()["n"] == 1

    c.close()
    print("hang_prewrite 全部断言通过")


if __name__ == "__main__":
    main()
