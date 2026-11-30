"""补货预警与 ABC 分析测试。"""

import analysis


def test_low_stock_returns_only_below_safety_line(database):
    """预警只包含低于安全库存的物料，缺口为库存减安全库存。"""
    database.add_item("A", "低库存", "", "把", 2, 10, 4)
    database.add_item("B", "正常", "", "把", 2, 10, 10)
    result = analysis.low_stock_items()
    assert [row["code"] for row in result] == ["A"]
    assert result[0]["gap"] == -6


def test_abc_creates_a_b_and_c_classes(database):
    """金额差异明显时分类产生 A、B、C，A 类从首项开始计入。"""
    for code, price, qty in [("A", 600, 1), ("B", 250, 1), ("C", 150, 1)]:
        database.add_item(code, code, "", "件", price, 0, qty + 1)
        item = database.list_items(code)[0]
        database.do_stock_change(item["id"], "out", qty)
    details, summary = analysis.abc_analysis()
    assert {row["class"] for row in details} == {"A", "B", "C"}
    assert details[0]["class"] == "A"
    assert details[0]["cum_pct"] <= 70
    assert summary["total_amount"] == 1000


def test_abc_without_outbound_is_safe(database):
    """沒有出庫流水時金額為零且不發生除零錯誤。"""
    database.add_item("A", "未出庫", "", "把", 20, 0, 3)
    details, summary = analysis.abc_analysis()
    assert summary["total_amount"] == 0
    assert details[0]["share_pct"] == 0
