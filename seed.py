"""MiniWMS 演示数据：首次运行时建立刀具物料和出库流水。"""

import db


def seed_data():
    """数据为空时插入演示物料和流水。"""
    db.init_db()
    if db.list_items():
        print("已存在数据，跳过")
        return
    products = [
        ("T001", "外圆车刀", "PCLNR2525M12", "把", 380, 8, 20),
        ("T002", "立铣刀", "Φ10×50 四刃", "支", 68, 15, 50),
        ("T003", "麻花钻头", "Φ8×120", "支", 18, 50, 130),
        ("T004", "丝锥", "M10×1.5", "支", 42, 20, 35),
        ("T005", "铰刀", "Φ12 H7", "支", 126, 8, 16),
        ("T006", "硬质合金刀片", "CNMG120408", "片", 32, 100, 160),
        ("T007", "刀柄", "BT40-ER32", "把", 860, 5, 12),
        ("T008", "铣刀盘", "Φ100 45度", "把", 1280, 3, 7),
        ("T009", "镗刀", "S25R-MCLNR12", "把", 520, 4, 9),
        ("T010", "中心钻", "A型 Φ3.15", "支", 16, 15, 25),
        ("T011", "合金锯片", "Φ250×2.0", "片", 245, 4, 15),
        ("T012", "砂轮", "WA46K Φ200", "片", 95, 10, 6),
    ]
    ids = {}
    for code, name, spec, unit, price, safe, stock in products:
        db.add_item(code, name, spec, unit, price, safe, stock)
        ids[code] = next(item["id"] for item in db.list_items() if item["code"] == code)
    issues = [("T008", 5), ("T007", 3), ("T001", 12), ("T009", 7), ("T005", 10),
              ("T006", 90), ("T002", 45), ("T004", 30), ("T003", 100), ("T011", 12)]
    for code, qty in issues:
        db.do_stock_change(ids[code], "out", qty, "演示领用")
    print("演示数据已写入：12 条物料档案及出库流水。")


if __name__ == "__main__":
    seed_data()
