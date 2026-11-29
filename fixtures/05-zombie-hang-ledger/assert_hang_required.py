#!/usr/bin/env python3
"""assert_hang_required.py —— 05 僵尸挂账总断言。

按 fixtures/05-zombie-hang-ledger/ 下两份夹具契约对真实实现对拍：
- hang_row_book/schema.json ：zh_hang 表臂的列、UNIQUE、BEFORE INSERT 触发器、收尸闸规则；
- exit_zombie_col/退出账列白名单.json：退出账禁止出现 zombie_seal/hang_hash（防选错臂/双写）。

断言主线：
1. 退出切僵尸成功后能指出唯一挂账证据（同票：树态/退出账/zh_hang 一起可见）；
2. 抽掉 zh_hang 行后收尸闸吐 HANG_REQUIRED（中文）、不发收号、不走成功路径；
3. 退出事务中途失败整体回滚：回运行态、无退出账、无挂账（无幽灵僵尸）；
4. 运行态预写被 BEFORE INSERT 拒；同 pid 二次插入被 UNIQUE 钉；
5. 收割成功只标 reaped_at 不物理删除；/hang/proof/{pid} 只读回 进程号/挂账有无/树态/valid；
6. 挂账灯与核证挂账有无同跳变；zh- 禁映射邻号。

用法：python -I assert_hang_required.py
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_BACKEND = _HERE.parent.parent / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

通过 = 0


def ok(msg: str) -> None:
    global 通过
    通过 += 1
    print(f"  ✓ {msg}")


def 载夹具(名: str) -> dict:
    return json.loads((_HERE / 名).read_text(encoding="utf-8"))


def main() -> None:
    os.environ["数据目录"] = tempfile.mkdtemp(prefix="reapbay-assert-")
    from app import seed
    from app.db import 连接
    from app.modules import 僵尸挂账, 进程信号收尸

    行契约 = 载夹具("hang_row_book/schema.json")
    列契约 = 载夹具("exit_zombie_col/退出账列白名单.json")

    seed.初始化库()
    c = 连接()
    进程信号收尸.演示复位(c)

    # ---- 夹具契约对拍：表结构 ----
    print("[1] 夹具契约：zh_hang 表结构 / 退出账列白名单")
    cols = {r["name"]: r for r in c.execute("PRAGMA table_info(zh_hang)").fetchall()}
    for 列 in 行契约["必备列"]:
        assert 列["名"] in cols, f"zh_hang 缺列 {列['名']}"
    进程号列 = cols["进程号"]
    assert 进程号列["notnull"] == 1, "zh_hang.进程号 须 NOT NULL"
    idx = c.execute("PRAGMA index_list(zh_hang)").fetchall()
    unique = [r for r in idx if r["unique"] == 1]
    assert any(
        c.execute(f'PRAGMA index_info("{r["name"]}")').fetchone()["name"] == "进程号"
        for r in unique
    ), "zh_hang.进程号 须有 UNIQUE 约束钉住挂账时刻"
    ok("zh_hang 必备列齐全，进程号 UNIQUE 在位")
    trg = c.execute(
        "SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name='zh_hang'"
    ).fetchall()
    assert trg and "BEFORE INSERT" in trg[0]["sql"].upper() and "RAISE" in trg[0]["sql"].upper()
    ok("BEFORE INSERT 触发器（禁运行态预写）在位")

    退列 = {r["name"] for r in c.execute("PRAGMA table_info(退出账)").fetchall()}
    assert 退列 == set(列契约["允许列"]), f"退出账列越界：{退列 ^ set(列契约['允许列'])}"
    assert not (退列 & set(列契约["禁止列"])), "退出账出现不可变僵尸字段=选错臂/双写"
    ok("退出账仅含白名单列，无 zombie_seal/hang_hash（未双写破臂）")

    # ---- 退出同票挂账：唯一证据 ----
    print("[2] 退出与挂账证据同票")
    进程信号收尸.登记进程(c, "501", "挂账试样", "1")
    进程信号收尸.登记进程(c, "502", "邻号试样", "1")
    out = 进程信号收尸.标记退出(c, "501", 7)
    h = c.execute("SELECT * FROM zh_hang WHERE 进程号='501'").fetchone()
    assert h is not None, "退出同票必须落 zh_hang 行"
    assert h["退出账号"] == out["账号"], "挂账行退出账号须指向本进程退出账"
    assert isinstance(h["hung_at"], int) and h["hung_at"] >= 10**18, "hung_at 须为纳秒整数"
    重算 = 僵尸挂账.挂账哈希("501", out["账号"], h["hung_at"])
    assert 重算 == h["挂账哈希"], "挂账哈希须可由本行三要素现算复现"
    态 = c.execute("SELECT 态 FROM 进程树 WHERE 进程号='501'").fetchone()["态"]
    assert 态 == "僵尸"
    assert c.execute("SELECT COUNT(*) n FROM 退出账 WHERE 进程号='501'").fetchone()["n"] == 1
    ok("501 退出后：树=僵尸、退出账 1 行、zh_hang 唯一行且哈希可复现")
    assert c.execute("SELECT COUNT(*) n FROM zh_hang WHERE 进程号='501'").fetchone()["n"] == 1
    ok("挂账证据唯一（pid 唯一约束）")

    # ---- 只读证据口 ----
    print("[3] 只读 /hang/proof/{pid}")
    p = 僵尸挂账.证据(c, "501")
    assert p["只读"] is True and p["进程号"] == "501"
    assert p["树态"] == "僵尸" and p["挂账有无"] is True and p["valid"] is True
    p0 = 僵尸挂账.证据(c, "502")
    assert p0["挂账有无"] is False and p0["树态"] == "运行" and p0["valid"] is False
    ok("证据口回 进程号/挂账有无/树态/valid；运行态进程挂账灯灭")

    # ---- 缺行即拒：HANG_REQUIRED ----
    print("[4] wipe_hang 场景：抽掉 zh_hang 行后收割")
    c.execute("DELETE FROM zh_hang WHERE 进程号='501'")
    c.commit()
    收前 = c.execute("SELECT COUNT(*) n FROM 收尸账").fetchone()["n"]
    try:
        进程信号收尸.收割僵尸(c, "501")
    except 僵尸挂账.缺挂账 as e:
        assert e.码 == "HANG_REQUIRED"
        assert any("一" <= ch <= "鿿" for ch in str(e)), "HANG_REQUIRED 文案须中文"
        收后 = c.execute("SELECT COUNT(*) n FROM 收尸账").fetchone()["n"]
        assert 收前 == 收后, "缺证禁止发收号"
        态后 = c.execute("SELECT 态 FROM 进程树 WHERE 进程号='501'").fetchone()["态"]
        assert 态后 == "僵尸", "被拒后进程须仍为僵尸"
        ok(f"缺行 → {e}；不发收号（{收前}->{收后}）、树态仍僵尸")
    else:
        raise AssertionError("无证僵尸竟走进收割成功路径")

    # 挂账灯随核证同跳变（501 现缺挂账 → valid 翻 false、灯灭）
    v = 进程信号收尸.校验收尸(c, "501")
    assert v["valid"] is False and v["挂账灯"] is False
    assert "501" in v["挂账对拍"]["缺挂账僵尸"]
    ok("缺证后收尸验 valid=false、挂账灯灭（与挂账有无同跳变）")

    # 补证后同跳变翻回
    hung = 僵尸挂账.现在纳秒()
    c.execute(
        "INSERT INTO zh_hang(挂账号,进程号,退出账号,挂账哈希,hung_at,挂账时) VALUES(?,?,?,?,?,?)",
        ("ZH-补证", "501", out["账号"], 僵尸挂账.挂账哈希("501", out["账号"], hung), hung,
         "2026-11-29T00:00:00.000000Z"),
    )
    c.commit()
    v2 = 进程信号收尸.校验收尸(c, "501")
    assert v2["valid"] is True and v2["挂账灯"] is True
    ok("补证后 valid=true、挂账灯亮（同跳变）")

    # ---- 收割成功路径与 reaped_at ----
    print("[5] 证据齐：收割成功，挂账行只标记不删除")
    r = 进程信号收尸.收割僵尸(c, "501")
    assert r["收号"].startswith("RP-")
    h2 = c.execute("SELECT * FROM zh_hang WHERE 进程号='501'").fetchone()
    assert h2 is not None and h2["reaped_at"] is not None and h2["收号"] == r["收号"]
    assert c.execute("SELECT 态 FROM 进程树 WHERE 进程号='501'").fetchone()["态"] == "已收"
    p2 = 僵尸挂账.证据(c, "501")
    assert p2["valid"] is True, "已收闭环：树=已收 且 挂账 reaped_at+收号齐"
    ok("收割成功：收尸账发收号、zh_hang 行保留并标 reaped_at/收号，证据口 valid=true")

    # ---- 运行态预写 / 二次插入 ----
    print("[6] 预写禁止与 pid 唯一")
    try:
        c.execute(
            "INSERT INTO zh_hang(挂账号,进程号,退出账号,挂账哈希,hung_at,挂账时) "
            "VALUES('ZH-RAW','502','EX-RAW','x',0,'1970-01-01T00:00:00Z')"
        )
    except sqlite3.IntegrityError as e:
        c.rollback()
        ok(f"运行态原生预写被 BEFORE INSERT ABORT：{e}")
    else:
        raise AssertionError("触发器未拦运行态预写")
    try:
        僵尸挂账.写挂账(c, "501", "EX-DUP")  # 501 已收，态非僵尸 → 先撞触发器
    except 僵尸挂账.挂账异常 as e:
        c.rollback()  # 触发器 ABORT 语句但事务仍开，显式回滚
        ok(f"已收 pid 再写挂账被拒：{e}")
    else:
        raise AssertionError("已收进程不应再落挂账")

    # ---- 半截退出：无幽灵僵尸 ----
    print("[7] 退出事务中途失败 → 回运行态、挂账空")
    进程信号收尸.登记进程(c, "503", "半截试样", "1")
    僵尸挂账.设半截故障(True)
    try:
        进程信号收尸.标记退出(c, "503", 1)
    except 进程信号收尸.收尸异常 as e:
        assert "回滚" in str(e)
        ok(f"半截退出抛失败闭异常：{e}")
    finally:
        僵尸挂账.设半截故障(False)
    态503 = c.execute("SELECT 态 FROM 进程树 WHERE 进程号='503'").fetchone()["态"]
    assert 态503 == "运行", "中途失败须回到运行态"
    assert c.execute("SELECT COUNT(*) n FROM zh_hang WHERE 进程号='503'").fetchone()["n"] == 0
    assert c.execute("SELECT COUNT(*) n FROM 退出账 WHERE 进程号='503'").fetchone()["n"] == 0
    assert c.execute("SELECT COUNT(*) n FROM 收割队列 WHERE 僵尸进程号='503'").fetchone()["n"] == 0
    ok("503 回运行态：无僵尸态、无挂账、无退出账、无队列（无幽灵僵尸）")
    # 故障解除后可正常退出
    进程信号收尸.标记退出(c, "503", 0)
    assert c.execute("SELECT 态 FROM 进程树 WHERE 进程号='503'").fetchone()["态"] == "僵尸"
    ok("故障解除后 503 正常退出落挂账")

    # ---- 邻号不串 ----
    print("[8] zh- 禁映射邻号")
    进程信号收尸.标记退出(c, "502", 0)
    行 = c.execute("SELECT * FROM zh_hang ORDER BY 进程号").fetchall()
    映射 = {r["进程号"]: r["退出账号"] for r in 行}
    for pid, 账 in 映射.items():
        真账 = c.execute("SELECT 账号 FROM 退出账 WHERE 进程号=?", (pid,)).fetchone()["账号"]
        assert 账 == 真账, f"pid {pid} 的挂账指到邻号 {账}"
    ok("每个挂账行的退出账号都指回本 pid 的退出账，无邻号映射")

    v终 = 进程信号收尸.校验收尸(c)
    assert v终["valid"] and v终["挂账灯"]

    # ---- 臂隔离：放行与否只由 zh_hang 分开 ----
    print("[9] 臂隔离：闸只认 zh_hang，不扫退出账、不认 zombie_seal")
    进程信号收尸.登记进程(c, "504", "臂隔离", "1")
    进程信号收尸.标记退出(c, "504", 0)
    # 9a) zh_hang 在、退出账行被篡改甚至删除：闸仍放行（退出账不是证据口）
    c.execute("UPDATE 退出账 SET 说明='被篡改' WHERE 进程号='504'")
    c.execute("DELETE FROM 退出账 WHERE 进程号='504'")
    c.commit()
    r4 = 进程信号收尸.收割僵尸(c, "504")
    assert r4["收号"].startswith("RP-"), "zh_hang 证据在就必须放行，退出账非闸口"
    ok("删退出账行不影响放行（指纹/退出账不是第二真相，闸不扫它）")
    # 9b) 反向：树是僵尸但 zh_hang 缺行 → 必 HANG_REQUIRED
    进程信号收尸.登记进程(c, "505", "臂隔离拒", "1")
    进程信号收尸.标记退出(c, "505", 0)
    c.execute("DELETE FROM zh_hang WHERE 进程号='505'")
    c.commit()
    try:
        进程信号收尸.收割僵尸(c, "505")
    except 僵尸挂账.缺挂账 as e:
        assert e.码 == "HANG_REQUIRED"
        ok("抽掉 zh_hang 必拒（与 9a 放行明确分开）；本臂无 zombie_seal，清空它无对象、也不参与闸判定")
    else:
        raise AssertionError("缺 zh_hang 行竟放行")
    c.close()
    print(f"\nassert_hang_required 全部通过（{通过} 项断言）")


if __name__ == "__main__":
    main()
