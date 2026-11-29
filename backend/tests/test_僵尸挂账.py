import os
import tempfile
import unittest

os.environ["数据目录"] = tempfile.mkdtemp(prefix="reapbay-hang-test-")

from app import seed
from app.db import 连接
from app.modules import 僵尸挂账, 进程信号收尸


class 僵尸挂账测试(unittest.TestCase):
    def setUp(self):
        seed.初始化库()
        c = 连接()
        进程信号收尸.演示复位(c)
        c.close()

    def test_退出同票挂账且证据唯一(self):
        c = 连接()
        进程信号收尸.登记进程(c, "10", "A", "1")
        out = 进程信号收尸.标记退出(c, "10", 0)
        row = c.execute("SELECT * FROM zh_hang WHERE 进程号='10'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["退出账号"], out["账号"])
        self.assertEqual(row["挂账哈希"], 僵尸挂账.挂账哈希("10", out["账号"], row["hung_at"]))
        self.assertGreaterEqual(row["hung_at"], 10**18)  # 纳秒
        self.assertIsNone(row["reaped_at"])
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM zh_hang WHERE 进程号='10'").fetchone()["n"], 1
        )
        c.close()

    def test_缺挂账收割吐_HANG_REQUIRED_且不发收号(self):
        c = 连接()
        进程信号收尸.登记进程(c, "11", "B", "1")
        进程信号收尸.标记退出(c, "11", 0)
        c.execute("DELETE FROM zh_hang WHERE 进程号='11'")
        c.commit()
        前 = c.execute("SELECT COUNT(*) n FROM 收尸账").fetchone()["n"]
        with self.assertRaises(僵尸挂账.缺挂账) as cm:
            进程信号收尸.收割僵尸(c, "11")
        self.assertEqual(cm.exception.码, "HANG_REQUIRED")
        self.assertIn("HANG_REQUIRED", str(cm.exception))
        后 = c.execute("SELECT COUNT(*) n FROM 收尸账").fetchone()["n"]
        self.assertEqual(前, 后)  # 不发收号
        self.assertEqual(
            c.execute("SELECT 态 FROM 进程树 WHERE 进程号='11'").fetchone()["态"], "僵尸"
        )
        c.close()

    def test_运行态预写被触发器拒(self):
        import sqlite3

        c = 连接()
        进程信号收尸.登记进程(c, "12", "C", "1")
        with self.assertRaises(sqlite3.IntegrityError):
            c.execute(
                "INSERT INTO zh_hang(挂账号,进程号,退出账号,挂账哈希,hung_at,挂账时) "
                "VALUES('ZH-X','12','EX-X','x',0,'1970-01-01T00:00:00Z')"
            )
        c.rollback()
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM zh_hang WHERE 进程号='12'").fetchone()["n"], 0
        )
        self.assertEqual(
            c.execute("SELECT 态 FROM 进程树 WHERE 进程号='12'").fetchone()["态"], "运行"
        )
        c.close()

    def test_同pid二次插入唯一约束(self):
        c = 连接()
        进程信号收尸.登记进程(c, "13", "D", "1")
        进程信号收尸.标记退出(c, "13", 0)
        with self.assertRaises(僵尸挂账.挂账异常):
            僵尸挂账.写挂账(c, "13", "EX-DUP")
        c.rollback()
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM zh_hang WHERE 进程号='13'").fetchone()["n"], 1
        )
        c.close()

    def test_半截退出回运行态无幽灵(self):
        c = 连接()
        进程信号收尸.登记进程(c, "14", "E", "1")
        僵尸挂账.设半截故障(True)
        try:
            with self.assertRaises(进程信号收尸.收尸异常):
                进程信号收尸.标记退出(c, "14", 1)
        finally:
            僵尸挂账.设半截故障(False)
        self.assertEqual(
            c.execute("SELECT 态 FROM 进程树 WHERE 进程号='14'").fetchone()["态"], "运行"
        )
        for 表, 列 in (("zh_hang", "进程号"), ("退出账", "进程号"), ("收割队列", "僵尸进程号")):
            self.assertEqual(
                c.execute(f"SELECT COUNT(*) n FROM {表} WHERE {列}='14'").fetchone()["n"], 0
            )
        c.close()

    def test_收割只标记reaped_at不物理删除(self):
        c = 连接()
        进程信号收尸.登记进程(c, "15", "F", "1")
        进程信号收尸.标记退出(c, "15", 0)
        r = 进程信号收尸.收割僵尸(c, "15")
        row = c.execute("SELECT * FROM zh_hang WHERE 进程号='15'").fetchone()
        self.assertIsNotNone(row)  # 行仍在
        self.assertIsNotNone(row["reaped_at"])
        self.assertEqual(row["收号"], r["收号"])
        self.assertTrue(僵尸挂账.证据(c, "15")["valid"])
        c.close()

    def test_退出账无不可变僵尸字段(self):
        c = 连接()
        列 = {r["name"] for r in c.execute("PRAGMA table_info(退出账)").fetchall()}
        self.assertEqual(列, {"账号", "进程号", "退出码", "退出时", "说明"})
        c.close()

    def test_挂账灯随核证同跳变(self):
        c = 连接()
        进程信号收尸.登记进程(c, "16", "G", "1")
        进程信号收尸.标记退出(c, "16", 0)
        v1 = 进程信号收尸.校验收尸(c)
        self.assertTrue(v1["valid"] and v1["挂账灯"])
        c.execute("DELETE FROM zh_hang WHERE 进程号='16'")
        c.commit()
        v2 = 进程信号收尸.校验收尸(c)
        self.assertFalse(v2["valid"] or v2["挂账灯"])
        self.assertIn("16", v2["挂账对拍"]["缺挂账僵尸"])
        c.close()


if __name__ == "__main__":
    unittest.main()
