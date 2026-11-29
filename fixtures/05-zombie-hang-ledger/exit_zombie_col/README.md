# exit_zombie_col/ —— 退出账不可变僵尸字段臂（未选臂）夹具

挂账证据必须二选一，禁止双写。本实现选的是 `../hang_row_book/` 的 zh_hang 表臂，
因此退出账（`退出账` 表）不得出现 `zombie_seal`、`hang_hash` 等不可变僵尸字段。

- `退出账列白名单.json`：退出账允许列与禁止列清单。
- `assert_hang_required.py` 启动时会按白名单对真实库 `PRAGMA table_info(退出账)` 对拍，
  发现禁止列立即判破臂失败。
