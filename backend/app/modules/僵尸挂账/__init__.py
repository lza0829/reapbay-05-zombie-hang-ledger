"""僵尸挂账 —— 挂账表落行臂（zh_hang 表是唯一挂账证据）。

选型（挂账证据劈开，二选一，禁止双写）：
    本实现走「僵尸挂账表落行臂」：退出同票向 zh_hang 落一行（含进程号、退出账号、
    挂账哈希、纳秒级 hung_at），收尸闸只查该表，缺行即拒（HANG_REQUIRED），不发收号。
    明确不走「退出账不可变僵尸字段臂」：退出账不新增 zombie_seal/hang_hash 列，
    也不把任何指纹缓存当第二真相去扫退出账。

硬约束：
1. 退出与挂账证据同票：进程树切僵尸、退出账落行、zh_hang 落行在同一 BEGIN IMMEDIATE 事务；
2. 运行态不得预写挂账：zh_hang 上 BEFORE INSERT 触发器只许态='僵尸' 的进程落行；
3. zh_hang.进程号 UNIQUE：pid 唯一约束钉住挂账时刻，同 pid 禁止二次插入；
4. 收尸闸只核 zh_hang（reaped_at 为空的行），缺证吐 HANG_REQUIRED 且不发收号；
5. 收割成功只在挂账行标 reaped_at（并记收号），禁止物理删除，留作对拍凭据；
6. hung_at 取 time.time_ns() 纳秒；挂账哈希由 (进程号,退出账号,hung_at) 现算，
   校验口重算比对，不缓存、不回扫退出账。
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import uuid
from datetime import datetime, timezone

__all__ = [
    "表名",
    "挂账异常",
    "缺挂账",
    "初始化",
    "复位",
    "现在纳秒",
    "挂账哈希",
    "写挂账",
    "核闸",
    "标记已收",
    "证据",
    "列表",
    "校验挂账",
    "设半截故障",
]

表名 = "zh_hang"
故障环境变量 = "REAPBAY_HANG_HALF_FAULT"

建表_sql = """
CREATE TABLE IF NOT EXISTS zh_hang (
  挂账号 TEXT PRIMARY KEY,
  进程号 TEXT NOT NULL UNIQUE,
  退出账号 TEXT NOT NULL,
  挂账哈希 TEXT NOT NULL,
  hung_at INTEGER NOT NULL,
  挂账时 TEXT NOT NULL,
  收号 TEXT NOT NULL DEFAULT '',
  reaped_at TEXT
);
"""

# 运行态预写检测：BEFORE INSERT 时进程树态必须已是僵尸（退出事务内先切态后落行）。
建触发器_sql = """
CREATE TRIGGER IF NOT EXISTS zh_hang_禁运行态预写
BEFORE INSERT ON zh_hang
BEGIN
  SELECT CASE
    WHEN (SELECT 态 FROM 进程树 WHERE 进程号 = NEW.进程号) IS NULL
      THEN RAISE(ABORT, '进程不在树，禁止落僵尸挂账')
    WHEN (SELECT 态 FROM 进程树 WHERE 进程号 = NEW.进程号) != '僵尸'
      THEN RAISE(ABORT, '运行态不得预写挂账：进程尚未切僵尸')
  END;
END;
"""


class 挂账异常(Exception):
    """僵尸挂账模块自身的失败闭异常。"""


class 缺挂账(挂账异常):
    """收尸闸缺证：码固定 HANG_REQUIRED，文案中文，且不发收号。"""

    码 = "HANG_REQUIRED"

    def __init__(self, 进程号: str):
        self.进程号 = 进程号
        super().__init__(
            "HANG_REQUIRED：进程 %s 查无有效僵尸挂账行，收尸闸拒绝放行，不发收号" % 进程号
        )


_强制半截故障 = False


def 设半截故障(开: bool) -> None:
    """测试钩子：模拟退出事务中途失败（与环境变量 REAPBAY_HANG_HALF_FAULT=1 等效）。"""
    global _强制半截故障
    _强制半截故障 = bool(开)


def 现在纳秒() -> int:
    return time_ns()


def time_ns() -> int:
    # 单独包一层，便于文档化口径：挂账时刻一律纳秒。
    import time

    return time.time_ns()


def _iso(ns: int) -> str:
    return datetime.fromtimestamp(ns / 1_000_000_000, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ"
    )


def 挂账哈希(进程号: str, 退出账号: str, hung_at: int) -> str:
    """挂账指纹：只由本行三要素现算，不读缓存、不扫退出账。"""
    料 = "|".join((str(进程号), str(退出账号), str(hung_at)))
    return hashlib.sha256(料.encode("utf-8")).hexdigest()


def 初始化(c: sqlite3.Connection) -> None:
    c.execute(建表_sql)
    c.execute(建触发器_sql)
    # 空桩翻牌：僵尸挂账已落账，不再是空桩。
    c.execute(
        "INSERT INTO 空桩(名,状态) VALUES('僵尸挂账','启用') "
        "ON CONFLICT(名) DO UPDATE SET 状态='启用'"
    )


def 复位(c: sqlite3.Connection) -> None:
    """演示复位用；收割路径禁止物理删除，不走这里。"""
    c.execute("DELETE FROM zh_hang")
    c.execute(
        "INSERT INTO 空桩(名,状态) VALUES('僵尸挂账','启用') "
        "ON CONFLICT(名) DO UPDATE SET 状态='启用'"
    )


def 写挂账(c: sqlite3.Connection, 进程号: str, 退出账号: str) -> dict:
    """退出事务内调用：同票落挂账行。

    调用方必须已在同一事务里把进程树态切成僵尸，否则 BEFORE INSERT 触发器拒。
    """
    hung_at = 现在纳秒()
    挂账号 = "ZH-" + uuid.uuid4().hex
    指纹 = 挂账哈希(进程号, 退出账号, hung_at)
    try:
        c.execute(
            "INSERT INTO zh_hang(挂账号,进程号,退出账号,挂账哈希,hung_at,挂账时) "
            "VALUES(?,?,?,?,?,?)",
            (挂账号, 进程号, 退出账号, 指纹, hung_at, _iso(hung_at)),
        )
    except sqlite3.IntegrityError as e:
        msg = str(e)
        if "运行态" in msg or "不在树" in msg:
            raise 挂账异常(msg) from e
        # 进程号 UNIQUE 命中：同 pid 二次插入，失败闭。
        raise 挂账异常("进程号 %s 已存在挂账，zh_hang 以 pid 唯一约束禁止二次插入" % 进程号) from e

    if _强制半截故障 or os.environ.get(故障环境变量) == "1":
        # 挂账行已写即炸：外层事务必须整体回滚——树上不是僵尸、挂账也必须空。
        raise RuntimeError("模拟退出事务中途失败（挂账落行后砍半），应由外层回滚")

    return {
        "挂账号": 挂账号,
        "进程号": 进程号,
        "退出账号": 退出账号,
        "挂账哈希": 指纹,
        "hung_at": hung_at,
    }


def 核闸(c: sqlite3.Connection, 进程号: str) -> sqlite3.Row:
    """收尸闸唯一证据口：只核 zh_hang 中该 pid 且未收割的行，缺行即 HANG_REQUIRED。

    不扫退出账、不看任何缓存指纹。必须在收割事务（BEGIN IMMEDIATE）内调用。
    """
    row = c.execute(
        "SELECT * FROM zh_hang WHERE 进程号=? AND reaped_at IS NULL",
        (进程号,),
    ).fetchone()
    if row is None:
        raise 缺挂账(进程号)
    return row


def 标记已收(c: sqlite3.Connection, 进程号: str, 收号: str, 收割时: str) -> None:
    """收割成功：挂账行打 reaped_at 标记并回填收号，禁止物理删除。"""
    改 = c.execute(
        "UPDATE zh_hang SET reaped_at=?, 收号=? WHERE 进程号=? AND reaped_at IS NULL",
        (收割时, 收号, 进程号),
    )
    if 改.rowcount != 1:
        # 走到这里说明核闸与标记之间证据丢了，失败闭。
        raise 缺挂账(进程号)


def 证据(c: sqlite3.Connection, 进程号: str) -> dict:
    """只读 /hang/proof/{pid}：回进程号、挂账有无、树态，并现算哈希核验。"""
    p = c.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (进程号,)).fetchone()
    row = c.execute("SELECT * FROM zh_hang WHERE 进程号=?", (进程号,)).fetchone()
    挂 = dict(row) if row is not None else None
    哈希核验 = None
    if 挂 is not None:
        重算 = 挂账哈希(进程号, 挂["退出账号"], 挂["hung_at"])
        哈希核验 = {"一致": 重算 == 挂["挂账哈希"], "重算值": 重算}
    # valid：证据链闭环——有挂账、哈希一致，且树态与挂账收割标记互相吻合。
    valid = False
    if 挂 is not None and 哈希核验["一致"]:
        if p is not None and p["态"] == "僵尸" and 挂["reaped_at"] is None:
            valid = True
        elif p is not None and p["态"] == "已收" and 挂["reaped_at"] is not None and 挂["收号"]:
            valid = True
    return {
        "只读": True,
        "进程号": 进程号,
        "树态": p["态"] if p is not None else None,
        "挂账有无": 挂 is not None,
        "挂账": 挂,
        "哈希核验": 哈希核验,
        "valid": valid,
    }


def 列表(c: sqlite3.Connection) -> list[dict]:
    return [
        dict(r)
        for r in c.execute("SELECT * FROM zh_hang ORDER BY hung_at").fetchall()
    ]


def 校验挂账(c: sqlite3.Connection) -> dict:
    """对拍：僵尸态 ↔ 未收挂账行必须一一对应，并现算哈希。"""
    僵尸 = [
        r["进程号"]
        for r in c.execute("SELECT 进程号 FROM 进程树 WHERE 态='僵尸'").fetchall()
    ]
    行们 = c.execute("SELECT * FROM zh_hang").fetchall()
    未收 = {r["进程号"]: dict(r) for r in 行们 if r["reaped_at"] is None}
    已收 = {r["进程号"]: dict(r) for r in 行们 if r["reaped_at"] is not None}

    缺挂账僵尸 = [pid for pid in 僵尸 if pid not in 未收]
    挂账无对应僵尸 = []
    for pid, h in 未收.items():
        p = c.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (pid,)).fetchone()
        if p is None or p["态"] != "僵尸":
            挂账无对应僵尸.append(pid)
    已收未闭环 = []
    for pid in 已收:
        p = c.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (pid,)).fetchone()
        if p is None or p["态"] != "已收":
            已收未闭环.append(pid)
    哈希不符 = []
    for r in 行们:
        if 挂账哈希(r["进程号"], r["退出账号"], r["hung_at"]) != r["挂账哈希"]:
            哈希不符.append(r["进程号"])

    valid = not (缺挂账僵尸 or 挂账无对应僵尸 or 已收未闭环 or 哈希不符)
    return {
        "valid": valid,
        "挂账总数": len(行们),
        "未收挂账": len(未收),
        "已收挂账": len(已收),
        "缺挂账僵尸": 缺挂账僵尸,
        "挂账无对应僵尸": 挂账无对应僵尸,
        "已收未闭环": 已收未闭环,
        "挂账哈希不符": 哈希不符,
    }
