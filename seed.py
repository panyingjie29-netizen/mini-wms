"""
seed.py —— 演示数据初始化脚本
==============================
插入 12 种刀具类物料 + 若干出库流水，让仪表盘、预警、ABC 分析页面有内容可看。
脚本幂等：items 表已有数据时直接退出，不重复插入。

运行方式：
    python seed.py
"""

import sys
from db import init_db, get_db, add_item, do_stock_change

# 物料数据：(编码, 名称, 规格, 单位, 单价, 安全库存, 期初库存)
ITEMS = [
    ("T001", "外圆车刀",  "CL25×25",   "把",  45.0,   20,  80),
    ("T002", "立铣刀",    "Φ10×50",    "把",  68.0,   15,  60),
    ("T003", "麻花钻头",  "Φ8×120",    "支",  12.5,   50, 200),
    ("T004", "丝锥",      "M8×1.25",   "支",  18.0,   30, 120),
    ("T005", "铰刀",      "Φ12H7",     "把", 135.0,   10,  40),
    ("T006", "数控刀片",  "CNMG120408","片", 320.0,   40, 160),  # 单价高
    ("T007", "刀柄",      "BT40-C20",  "个", 480.0,    8,  30),  # 单价高
    ("T008", "铣刀盘",    "Φ80×5T",    "个", 950.0,    5,   8),  # 单价最高，库存低于安全
    ("T009", "镗刀",      "Φ50×200",   "把", 260.0,    6,   4),  # 库存低于安全
    ("T010", "中心钻",    "A2.5/6.3",  "支",  22.0,   30,  25),  # 库存低于安全
    ("T011", "锯片铣刀",  "Φ100×2.5",  "片",  88.0,   10,  35),
    ("T012", "砂轮",      "WA60K",     "片",  55.0,   12,  50),
]

# 出库流水：(物料编码, 出库数量, 备注)
# 覆盖几个不同价位，让 ABC 能出现 A/B/C 三类
OUTBOUND = [
    ("T006", 60, "一车间 11 月领用"),   # 数控刀片：60×320=19200 → A 类
    ("T006", 40, "二车间 11 月领用"),
    ("T007", 15, "加工中心换刀柄"),     # 刀柄：15×480=7200  → A/B 类
    ("T008",  3, "铣削工序消耗"),       # 铣刀盘：3×950=2850 → B 类
    ("T005", 18, "精加工铰孔"),         # 铰刀：18×135=2430  → B 类
    ("T009",  2, "镗孔工序"),           # 镗刀：2×260=520    → C 类
    ("T003", 80, "钻孔批量消耗"),       # 钻头：80×12.5=1000 → C 类
    ("T001", 30, "车削外圆"),           # 车刀：30×45=1350   → C 类
    ("T004", 20, "攻丝工序"),
    ("T011", 10, "切槽工序"),
]


def main():
    init_db()
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) c FROM items").fetchone()["c"]
    conn.close()

    if count > 0:
        print(f"items 表已有 {count} 条数据，跳过 seed（如需重置请先删除 wms.db）")
        sys.exit(0)

    # 建立编码→id 的映射，供后续出库使用
    code_map: dict[str, int] = {}
    for code, name, spec, unit, price, safe_stock, first_stock in ITEMS:
        add_item(code, name, spec, unit, price, safe_stock, first_stock)

    # 重新查一遍拿到 id
    conn = get_db()
    for row in conn.execute("SELECT id, code FROM items"):
        code_map[row["code"]] = row["id"]
    conn.close()

    # 写出库流水
    for code, qty, note in OUTBOUND:
        item_id = code_map.get(code)
        if item_id is None:
            print(f"警告：找不到编码 {code}，跳过出库流水")
            continue
        ok, msg = do_stock_change(item_id, "out", qty, note)
        if not ok:
            print(f"警告：{code} 出库 {qty} 失败：{msg}")

    print(f"seed 完成：写入 {len(ITEMS)} 条物料，{len(OUTBOUND)} 笔出库流水")


if __name__ == "__main__":
    main()
