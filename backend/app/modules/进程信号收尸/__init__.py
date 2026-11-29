"""进程信号收尸 —— 口径：收割队列表为唯一真相（真 H3 表臂默认）。

硬约束：
1. 退出必须同票落退出账；态切为僵尸直至收割；
2. 收割必须写收尸账并清僵尸态；半截失败闭；
3. 孤儿过继到哨兵进程号 `1` 须可解释；
4. 同进程并发退出与收割经 BEGIN IMMEDIATE 串行；
5. 僵尸挂账（zh_hang 表臂）：退出与挂账证据同票，收尸闸只核 zh_hang，
   缺证吐 HANG_REQUIRED 且不发收号；无证据僵尸禁止走进收割成功路径。
"""

from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from app.modules import 僵尸挂账

__all__ = [
    "口径名",
    "初始化",
    "事务",
    "现在",
    "登记进程",
    "投递信号",
    "标记退出",
    "收割僵尸",
    "过继孤儿",
    "校验收尸",
    "总览",
    "演示复位",
]

口径名 = "收割队列表"


def 现在() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 初始化(c: sqlite3.Connection) -> None:
    c.execute(
        "CREATE TABLE IF NOT EXISTS 收割队列 ("
        "编号 INTEGER PRIMARY KEY AUTOINCREMENT, "
        "僵尸进程号 TEXT NOT NULL UNIQUE, "
        "入队时 TEXT NOT NULL, "
        "状态 TEXT NOT NULL DEFAULT '待收')"
    )
    c.execute(
        "INSERT OR IGNORE INTO 进程树(进程号,父进程号,名,态,信号掩码,入树时,更新时) "
        "VALUES('1','','哨兵','运行','','1970-01-01T00:00:00Z','1970-01-01T00:00:00Z')"
    )
    僵尸挂账.初始化(c)


@contextmanager
def 事务(c: sqlite3.Connection):
    c.execute("BEGIN IMMEDIATE")
    try:
        yield
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise


class 收尸异常(Exception):
    pass


def 登记进程(c: sqlite3.Connection, 进程号: str, 名: str, 父进程号: str = "1") -> dict:
    ts = 现在()
    if 进程号 == "1":
        raise 收尸异常("哨兵进程号保留")
    父 = c.execute("SELECT 进程号,态 FROM 进程树 WHERE 进程号=?", (父进程号,)).fetchone()
    if 父 is None:
        raise 收尸异常(f"父进程 {父进程号} 不存在")
    if 父["态"] in ("僵尸", "已收"):
        raise 收尸异常(f"父进程 {父进程号} 态={父['态']} 不可挂子")
    旧 = c.execute("SELECT 1 FROM 进程树 WHERE 进程号=?", (进程号,)).fetchone()
    if 旧:
        raise 收尸异常(f"进程号 {进程号} 已在树")
    with 事务(c):
        c.execute(
            "INSERT INTO 进程树(进程号,父进程号,名,态,信号掩码,入树时,更新时) VALUES(?,?,?,'运行','',?,?)",
            (进程号, 父进程号, 名, ts, ts),
        )
    return {"ok": True, "进程号": 进程号, "父进程号": 父进程号}


def 投递信号(c: sqlite3.Connection, 目标进程号: str, 信号名: str) -> dict:
    ts = 现在()
    p = c.execute("SELECT * FROM 进程树 WHERE 进程号=?", (目标进程号,)).fetchone()
    if p is None:
        raise 收尸异常(f"目标 {目标进程号} 不在树")
    if p["态"] in ("僵尸", "已收"):
        raise 收尸异常(f"目标态={p['态']} 拒投递")
    掩 = (p["信号掩码"] or "").split(",") if p["信号掩码"] else []
    掩 = [x for x in 掩 if x]
    if 信号名 in 掩 and 信号名 not in ("SIGKILL", "SIGSTOP"):
        令号 = "SIG-" + uuid.uuid4().hex[:10]
        with 事务(c):
            c.execute(
                "INSERT INTO 信号廊(令号,目标进程号,信号名,状态,投递时,说明) VALUES(?,?,?,'掩码忽略',?,?)",
                (令号, 目标进程号, 信号名, ts, "命中掩码"),
            )
        return {"ok": True, "令号": 令号, "状态": "掩码忽略"}
    令号 = "SIG-" + uuid.uuid4().hex[:10]
    with 事务(c):
        c.execute(
            "INSERT INTO 信号廊(令号,目标进程号,信号名,状态,投递时,说明) VALUES(?,?,?,'已投递',?,?)",
            (令号, 目标进程号, 信号名, ts, ""),
        )
        c.execute("UPDATE 进程树 SET 更新时=? WHERE 进程号=?", (ts, 目标进程号))
    return {"ok": True, "令号": 令号, "状态": "已投递"}


def 标记退出(c: sqlite3.Connection, 进程号: str, 退出码: int = 0) -> dict:
    ts = 现在()
    if 进程号 == "1":
        raise 收尸异常("哨兵不可退出")
    p = c.execute("SELECT * FROM 进程树 WHERE 进程号=?", (进程号,)).fetchone()
    if p is None:
        raise 收尸异常(f"进程 {进程号} 不在树")
    if p["态"] == "已收":
        raise 收尸异常("已收进程不可再退出")
    if p["态"] == "僵尸":
        raise 收尸异常("已是僵尸")
    账号 = "EX-" + uuid.uuid4().hex[:10]
    try:
        with 事务(c):
            # 事务内复查：抢锁后态可能已被并发退出改掉，双退出必须有一个失败闭。
            态 = c.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (进程号,)).fetchone()["态"]
            if 态 != "运行":
                raise 收尸异常(f"态={态}，并发退出失败闭（退出与挂账均不落）")
            c.execute(
                "UPDATE 进程树 SET 态='僵尸', 更新时=? WHERE 进程号=?",
                (ts, 进程号),
            )
            c.execute(
                "INSERT INTO 退出账(账号,进程号,退出码,退出时,说明) VALUES(?,?,?,?,?)",
                (账号, 进程号, int(退出码), ts, ""),
            )
            c.execute(
                "INSERT INTO 收割队列(僵尸进程号,入队时,状态) VALUES(?,?, '待收')",
                (进程号, ts),
            )
            # 挂账证据与退出同票：此时态已切僵尸，BEFORE INSERT 触发器才放行。
            挂账 = 僵尸挂账.写挂账(c, 进程号, 账号)
            # 子进程过继到哨兵
            kids = c.execute(
                "SELECT 进程号 FROM 进程树 WHERE 父进程号=? AND 态 NOT IN ('已收')",
                (进程号,),
            ).fetchall()
            for k in kids:
                c.execute(
                    "UPDATE 进程树 SET 父进程号='1', 更新时=? WHERE 进程号=?",
                    (ts, k["进程号"]),
                )
    except RuntimeError as e:
        # 退出事务中途失败：事务已整体回滚，进程回到运行态、无退出账、无挂账。
        raise 收尸异常("退出事务中途失败已回滚，进程回到运行态：" + str(e)) from e
    return {
        "ok": True,
        "账号": 账号,
        "进程号": 进程号,
        "态": "僵尸",
        "过继数": len(kids),
        "挂账号": 挂账["挂账号"],
        "挂账哈希": 挂账["挂账哈希"],
    }


def 收割僵尸(c: sqlite3.Connection, 僵尸进程号: str, 收割方: str | None = None) -> dict:
    ts = 现在()
    # 全部权威检查放进 BEGIN IMMEDIATE 事务：退出与收割抢锁时后者失败闭。
    with 事务(c):
        p = c.execute("SELECT * FROM 进程树 WHERE 进程号=?", (僵尸进程号,)).fetchone()
        if p is None:
            raise 收尸异常(f"进程 {僵尸进程号} 不在树")
        if p["态"] != "僵尸":
            raise 收尸异常(f"态={p['态']} 非僵尸，拒收割（抢锁失败闭）")
        # 收尸闸唯一证据口：只核 zh_hang 未收行；缺证直接 HANG_REQUIRED，
        # 此刻连收号都尚未生成——缺证绝不发收号、绝不走进收割成功路径。
        挂 = 僵尸挂账.核闸(c, 僵尸进程号)
        q = c.execute(
            "SELECT * FROM 收割队列 WHERE 僵尸进程号=? AND 状态='待收'",
            (僵尸进程号,),
        ).fetchone()
        if q is None:
            raise 收尸异常("收割队列无待收行，失败闭")
        谁 = 收割方 or (p["父进程号"] or "1")
        收号 = "RP-" + uuid.uuid4().hex[:10]
        c.execute(
            "UPDATE 进程树 SET 态='已收', 更新时=? WHERE 进程号=?",
            (ts, 僵尸进程号),
        )
        c.execute(
            "UPDATE 收割队列 SET 状态='已收' WHERE 僵尸进程号=? AND 状态='待收'",
            (僵尸进程号,),
        )
        c.execute(
            "INSERT INTO 收尸账(收号,僵尸进程号,收割方,收割时,说明) VALUES(?,?,?,?,?)",
            (收号, 僵尸进程号, 谁, ts, ""),
        )
        # 挂账行只标 reaped_at + 回填收号，禁止物理删除，留作对拍凭据。
        僵尸挂账.标记已收(c, 僵尸进程号, 收号, ts)
    return {
        "ok": True,
        "收号": 收号,
        "僵尸进程号": 僵尸进程号,
        "收割方": 谁,
        "挂账号": 挂["挂账号"],
        "挂账哈希": 挂["挂账哈希"],
    }


def 过继孤儿(c: sqlite3.Connection, 进程号: str, 新父: str = "1") -> dict:
    ts = 现在()
    p = c.execute("SELECT * FROM 进程树 WHERE 进程号=?", (进程号,)).fetchone()
    if p is None:
        raise 收尸异常("进程不在树")
    if p["态"] in ("僵尸", "已收"):
        raise 收尸异常("僵尸/已收不可过继操作口（退出路径已自动过继其子）")
    父 = c.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (新父,)).fetchone()
    if 父 is None or 父["态"] in ("僵尸", "已收"):
        raise 收尸异常("新父不可用")
    with 事务(c):
        c.execute(
            "UPDATE 进程树 SET 父进程号=?, 更新时=? WHERE 进程号=?",
            (新父, ts, 进程号),
        )
    return {"ok": True, "进程号": 进程号, "父进程号": 新父}


def 校验收尸(c: sqlite3.Connection, 进程号: str | None = None) -> dict:
    僵尸 = [
        dict(r)
        for r in c.execute("SELECT * FROM 进程树 WHERE 态='僵尸' ORDER BY 进程号").fetchall()
    ]
    待收 = [
        dict(r)
        for r in c.execute("SELECT * FROM 收割队列 WHERE 状态='待收' ORDER BY 编号").fetchall()
    ]
    幽灵 = []
    for z in 僵尸:
        hit = any(q["僵尸进程号"] == z["进程号"] for q in 待收)
        if not hit:
            幽灵.append(z["进程号"])
    多队 = []
    for q in 待收:
        p = c.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (q["僵尸进程号"],)).fetchone()
        if p is None or p["态"] != "僵尸":
            多队.append(q["僵尸进程号"])
    valid = len(幽灵) == 0 and len(多队) == 0
    # 挂账对拍：挂账灯与这里的挂账有无结论同源、同跳变（都只读 zh_hang）。
    挂 = 僵尸挂账.校验挂账(c)
    挂账灯 = 挂["valid"] and len(挂["缺挂账僵尸"]) == 0
    valid = valid and 挂["valid"]
    out = {
        "valid": valid,
        "口径": 口径名,
        "僵尸数": len(僵尸),
        "待收数": len(待收),
        "幽灵僵尸无队": 幽灵,
        "队列无对应僵尸": 多队,
        "挂账灯": 挂账灯,
        "挂账对拍": 挂,
    }
    if 进程号:
        焦点 = c.execute("SELECT * FROM 进程树 WHERE 进程号=?", (进程号,)).fetchone()
        out["焦点"] = dict(焦点) if 焦点 is not None else {}
        out["焦点挂账证据"] = 僵尸挂账.证据(c, 进程号)
    return out


def 总览(c: sqlite3.Connection) -> dict:
    return {
        "进程": c.execute("SELECT COUNT(*) n FROM 进程树").fetchone()["n"],
        "运行": c.execute("SELECT COUNT(*) n FROM 进程树 WHERE 态='运行'").fetchone()["n"],
        "僵尸": c.execute("SELECT COUNT(*) n FROM 进程树 WHERE 态='僵尸'").fetchone()["n"],
        "已收": c.execute("SELECT COUNT(*) n FROM 进程树 WHERE 态='已收'").fetchone()["n"],
        "信号在途": c.execute("SELECT COUNT(*) n FROM 信号廊 WHERE 状态='已投递'").fetchone()["n"],
        "待收队列": c.execute("SELECT COUNT(*) n FROM 收割队列 WHERE 状态='待收'").fetchone()["n"],
        "挂账未收": c.execute(
            "SELECT COUNT(*) n FROM zh_hang WHERE reaped_at IS NULL"
        ).fetchone()["n"],
        "空桩": c.execute("SELECT COUNT(*) n FROM 空桩").fetchone()["n"],
    }


def 演示复位(c: sqlite3.Connection) -> dict:
    from app.seed import 建表

    c.executescript(建表)
    初始化(c)
    if c.in_transaction:
        c.commit()
    for t in ("收尸账", "收割队列", "退出账", "信号廊"):
        c.execute(f"DELETE FROM {t}")
    c.execute("DELETE FROM 进程树 WHERE 进程号 != '1'")
    c.execute(
        "UPDATE 进程树 SET 态='运行', 父进程号='', 更新时=? WHERE 进程号='1'",
        (现在(),),
    )
    # 挂账表复位（仅演示用；收割路径只标 reaped_at，禁止物理删除）。
    僵尸挂账.复位(c)
    c.commit()
    return {"ok": True}
