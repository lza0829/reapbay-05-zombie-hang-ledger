#!/usr/bin/env python3
"""hang_race.py —— 并发双退出 / 退出与收割交错，指纹不得串到邻进程。

覆盖：
1. 两个相邻 pid 并发退出：各得各的挂账行，挂账号/退出账号/哈希互不串号（zh- 禁映射邻号）；
2. 同一 pid 并发双退出：恰好一个成功，另一个失败闭，zh_hang 只有一行、一退出账；
3. 退出与收割交错：缺证窗口内收割被 HANG_REQUIRED 拒；证据齐后收割成功，
   收号只回填本 pid 挂账行，邻进程挂账行不受影响；
4. hung_at 为纳秒整数；并发双退出不得串指纹。

用法：python -I hang_race.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import traceback
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent.parent / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))


def main() -> None:
    os.environ["数据目录"] = tempfile.mkdtemp(prefix="reapbay-race-")
    from app import seed
    from app.db import 连接
    from app.modules import 僵尸挂账, 进程信号收尸

    seed.初始化库()
    base = 连接()
    进程信号收尸.演示复位(base)
    进程信号收尸.登记进程(base, "701", "邻号甲", "1")
    进程信号收尸.登记进程(base, "702", "邻号乙", "1")
    进程信号收尸.登记进程(base, "801", "双退甲", "1")
    base.close()

    # 1) 相邻 pid 并发退出
    结果: dict[str, object] = {}
    错: list[BaseException] = []

    def 退(pid: str) -> None:
        c = 连接()
        try:
            结果[pid] = 进程信号收尸.标记退出(c, pid, 0)
        except BaseException as e:  # noqa: BLE001 - 并发收集
            错.append(e)
            traceback.print_exc()
        finally:
            c.close()

    t1 = threading.Thread(target=退, args=("701",))
    t2 = threading.Thread(target=退, args=("702",))
    t1.start(); t2.start(); t1.join(); t2.join()
    assert not 错, f"邻号并发退出不应失败：{错}"
    c = 连接()
    h701 = c.execute("SELECT * FROM zh_hang WHERE 进程号='701'").fetchone()
    h702 = c.execute("SELECT * FROM zh_hang WHERE 进程号='702'").fetchone()
    assert h701 is not None and h702 is not None
    assert h701["退出账号"] == 结果["701"]["账号"] and h702["退出账号"] == 结果["702"]["账号"]
    assert h701["挂账号"] != h702["挂账号"] and h701["挂账哈希"] != h702["挂账哈希"]
    assert h701["退出账号"] != h702["退出账号"]
    assert isinstance(h701["hung_at"], int) and isinstance(h702["hung_at"], int)
    print("[符合预期] 701/702 并发退出各得各的挂账，zh- 未串邻号：",
          h701["挂账号"][:10], h702["挂账号"][:10])

    # 2) 同一 pid 并发双退出
    双果: list[object] = []
    双错: list[BaseException] = []
    锁 = threading.Lock()

    def 双退() -> None:
        cc = 连接()
        try:
            r = 进程信号收尸.标记退出(cc, "801", 0)
            with 锁:
                双果.append(r)
        except BaseException as e:  # noqa: BLE001
            with 锁:
                双错.append(e)
        finally:
            cc.close()

    ts = [threading.Thread(target=双退) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(双果) == 1 and len(双错) == 1, f"双退出须一成一败，得 成={len(双果)} 败={len(双错)}"
    assert c.execute("SELECT COUNT(*) n FROM zh_hang WHERE 进程号='801'").fetchone()["n"] == 1
    assert c.execute("SELECT COUNT(*) n FROM 退出账 WHERE 进程号='801'").fetchone()["n"] == 1
    print(f"[符合预期] 801 双退出一成一败：{双错[0]}")

    # 3a) 缺证窗口：先物理删 701 挂账行（模拟证据缺失），收割必须 HANG_REQUIRED
    c.execute("DELETE FROM zh_hang WHERE 进程号='701'")
    c.commit()
    收前 = c.execute("SELECT COUNT(*) n FROM 收尸账").fetchone()["n"]
    try:
        进程信号收尸.收割僵尸(c, "701")
    except 僵尸挂账.缺挂账 as e:
        assert e.码 == "HANG_REQUIRED"
        收后 = c.execute("SELECT COUNT(*) n FROM 收尸账").fetchone()["n"]
        assert 收前 == 收后, "缺证拒收割不得发收号"
        print(f"[符合预期] 701 缺挂账被闸拒：{e}")
    else:
        raise SystemExit("[破防] 缺证僵尸走进收割成功路径")

    # 3b) 证据齐的 702 正常收割；701 挂账仍缺、状态互不污染
    r = 进程信号收尸.收割僵尸(c, "702")
    h702b = c.execute("SELECT * FROM zh_hang WHERE 进程号='702'").fetchone()
    assert h702b["reaped_at"] is not None and h702b["收号"] == r["收号"]
    assert c.execute("SELECT 态 FROM 进程树 WHERE 进程号='702'").fetchone()["态"] == "已收"
    assert c.execute("SELECT COUNT(*) n FROM zh_hang WHERE 进程号='701'").fetchone()["n"] == 0
    态701 = c.execute("SELECT 态 FROM 进程树 WHERE 进程号='701'").fetchone()["态"]
    assert 态701 == "僵尸", "701 缺证被拒后须仍是僵尸，未被收割"
    print(f"[符合预期] 702 收割成功并回填挂账 reaped_at/收号={r['收号']}；701 仍僵尸且无挂账")

    # 3c) 重复收割 702：树态=已收 先被失败闭拦下（挂账闸也已无未收行），不得再发收号
    收号集前 = {r["收号"] for r in c.execute("SELECT 收号 FROM 收尸账").fetchall()}
    try:
        进程信号收尸.收割僵尸(c, "702")
    except (进程信号收尸.收尸异常, 僵尸挂账.缺挂账) as e:
        print(f"[符合预期] 702 重复收割失败闭（树态/挂账闸任一即拒）：{e}")
    else:
        raise SystemExit("[破防] 已收进程重复收割未被拦")
    收号集后 = {r["收号"] for r in c.execute("SELECT 收号 FROM 收尸账").fetchall()}
    assert 收号集前 == 收号集后, "重复收割不得再发收号"

    # 4) 总对拍：701 是本脚本故意制造的在案缺行故障，其余必须全部有效、无串号
    对拍 = 僵尸挂账.校验挂账(c)
    assert 对拍["挂账哈希不符"] == [], "指纹串号会表现为哈希不符"
    assert 对拍["缺挂账僵尸"] == ["701"], f"只许 701 在案缺行：{对拍}"
    assert 对拍["挂账无对应僵尸"] == [] and 对拍["已收未闭环"] == []
    v = 进程信号收尸.校验收尸(c)
    assert v["valid"] is False and v["挂账灯"] is False, "在案故障期间整体 valid 必须翻 false"
    assert v["挂账对拍"]["缺挂账僵尸"] == ["701"]
    # 故障修复（补回 701 挂账行）后整体恢复 valid
    账701 = c.execute("SELECT 账号 FROM 退出账 WHERE 进程号='701'").fetchone()["账号"]
    hung = 僵尸挂账.现在纳秒()
    c.execute(
        "INSERT INTO zh_hang(挂账号,进程号,退出账号,挂账哈希,hung_at,挂账时) VALUES(?,?,?,?,?,?)",
        ("ZH-补701", "701", 账701, 僵尸挂账.挂账哈希("701", 账701, hung), hung,
         "2026-11-29T00:00:00.000000Z"),
    )
    c.commit()
    v修 = 进程信号收尸.校验收尸(c)
    assert v修["valid"] and v修["挂账灯"], f"补证后须恢复：{v修}"
    print("[符合预期] 在案故障 701 使 valid=false/灯灭，补证后 valid=true/灯亮，全程无串号")
    c.close()
    print("hang_race 全部断言通过")


if __name__ == "__main__":
    main()
