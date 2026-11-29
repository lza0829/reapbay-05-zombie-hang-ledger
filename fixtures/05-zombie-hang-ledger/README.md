# 05-zombie-hang-ledger · 僵尸挂账

选型：**僵尸挂账表落行臂（zh_hang 表臂）**。挂账证据劈开二选一，禁止双写——
退出账不新增 `zombie_seal`/`hang_hash` 列（见 `exit_zombie_col/退出账列白名单.json`），
收尸闸只核 `zh_hang` 表。

## 契约夹具

| 路径 | 作用 |
| --- | --- |
| `hang_row_book/schema.json` | zh_hang 列、`进程号 UNIQUE`、`BEFORE INSERT` 禁预写触发器、收尸闸查表规则 |
| `hang_row_book/样例挂账行.json` | 挂账行形状样板 |
| `exit_zombie_col/退出账列白名单.json` | 退出账允许列/禁止列，发现 `zombie_seal` 等即判破臂 |

## 脚本（均可用 `python -I` 直接跑，自带临时库）

| 脚本 | 打什么 |
| --- | --- |
| `assert_hang_required.py` | 总断言（18 项）：同票证据、HANG_REQUIRED 中文且不发收号、半截回滚、预写拒绝、UNIQUE、reaped_at 不物理删除、挂账灯同跳变、zh- 不串邻号、臂隔离 |
| `hang_prewrite.py` | 运行态预写：模块路径与原生 SQL 都必须被 BEFORE INSERT 触发器 ABORT；同 pid 二次插入被 UNIQUE 钉死 |
| `hang_race.py` | 邻号并发退出不串指纹；同 pid 双退出一成一败；缺证窗口 HANG_REQUIRED；补证后 valid/挂账灯恢复 |
| `wipe_hang.py` | chaos 工具：直连 sqlite 物理删 zh_hang 行（专打缺行），`--try-reap` 验证闸吐 HANG_REQUIRED 且收尸账不增行 |

`wipe_hang.py` 针对真实库的用法：

```bash
python -I wipe_hang.py --db <库路径>/收尸湾.db --pid 501 --try-reap 501
python -I wipe_hang.py --db <库路径>/收尸湾.db --all
```

## 关键不变量

- 退出与挂账证据同票（同一 `BEGIN IMMEDIATE` 事务：树切僵尸 + 退出账 + 收割队列 + zh_hang）；
- 事务中途失败整体回滚：回运行态、无退出账、无挂账、无队列（无幽灵僵尸）；
- `zh_hang.进程号` UNIQUE 钉住挂账时刻，同 pid 禁二次插入；
- `hung_at` 为 `time.time_ns()` 纳秒；挂账哈希 `sha256(进程号|退出账号|hung_at)` 现算，不缓存、不回扫退出账；
- 收割成功只在挂账行标 `reaped_at` 并回填收号，禁止物理删除；
- 只读证据口：`GET /hang/proof/{pid}`，回 进程号 / 挂账有无 / 树态 / valid。
