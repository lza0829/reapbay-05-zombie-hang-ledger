# hang_row_book/ —— 僵尸挂账表落行臂夹具

- `schema.json`：zh_hang 表的列、UNIQUE 约束、BEFORE INSERT 触发器与收尸闸查表规则契约。
- `样例挂账行.json`：挂账行形状样板。

断言入口：上级目录 `assert_hang_required.py` 会读取 `schema.json`，对真实库做
`PRAGMA table_info(zh_hang)` 与触发器对拍；`wipe_hang.py` 专打本表缺行。
