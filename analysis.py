"""
analysis.py —— 分析层
======================
两个实用功能：

1. 补货预警（低库存检测）
   当前库存 < 安全库存 → 触发预警，按缺口从大到小排序。

2. ABC 分类（帕累托分析，库存管理的经典方法）
   思路：按"出库金额"（数量 × 单价，累计求和）给物料排序：
     - A 类：累计金额占比前 70%     —— 重点管控对象
     - B 类：累计占比 70% ~ 90%     —— 常规管控
     - C 类：累计占比 90% ~ 100%    —— 简化管控
   这样仓库管理者的精力优先花在价值最高的少数物料上。
"""

from db import get_db


def low_stock_items():
    """返回库存低于安全线的物料列表（含缺口）。"""
    conn = get_db()
    rows = conn.execute(
        """SELECT *, (stock - safe_stock) AS gap
           FROM items WHERE stock < safe_stock
           ORDER BY gap ASC"""
    ).fetchall()
    conn.close()
    return rows


def abc_analysis():
    """
    返回 (明细列表, 汇总字典)。
    明细每行包含：物料信息、总出库量、总出库金额、累计占比、类别。
    """
    conn = get_db()
    # 每个物料的出库总量（只统计 'out' 流水）
    rows = conn.execute(
        """
        SELECT i.id, i.code, i.name, i.spec, i.unit, i.price,
               COALESCE(SUM(r.qty), 0) AS total_qty
        FROM items i
        LEFT JOIN records r ON r.item_id = i.id AND r.direction = 'out'
        GROUP BY i.id
        """
    ).fetchall()
    conn.close()

    details = []
    for r in rows:
        details.append(dict(r))

    total_amount = sum(d["price"] * d["total_qty"] for d in details)
    cumulative = 0.0

    # 先算总额，再按出库金额降序累计归类
    details.sort(key=lambda d: d["price"] * d["total_qty"], reverse=True)
    for d in details:
        amount = d["price"] * d["total_qty"]
        share = (amount / total_amount) if total_amount else 0.0
        cum_before = cumulative      # 本物料之前已累计的占比
        cumulative += share
        d["amount"] = round(amount, 2)
        d["share_pct"] = round(share * 100, 1)
        d["cum_pct"] = round(cumulative * 100, 1)
        # 判定依据是"加进来之前"的累计占比：
        # 把小数据集里第一个（也是唯一）物料错判成 C 类的边界问题修掉了
        d["class"] = (
            "A" if cum_before < 0.70 else
            "B" if cum_before < 0.90 else
            "C"
        )
        # 无出库数据时（total_amount == 0），所有物料归 C 类
        if total_amount == 0:
            d["class"] = "C"
    summary = {
        "total_amount": round(total_amount, 2),
        "a_count": sum(1 for d in details if d["class"] == "A"),
        "b_count": sum(1 for d in details if d["class"] == "B"),
        "c_count": sum(1 for d in details if d["class"] == "C"),
    }
    return details, summary


def dashboard_stats():
    """首页仪表盘数字：物料总数、预警数、今日入库/出库笔数与总量。"""
    conn = get_db()
    items_total = conn.execute("SELECT COUNT(*) c FROM items").fetchone()["c"]
    alerts = conn.execute(
        "SELECT COUNT(*) c FROM items WHERE stock < safe_stock"
    ).fetchone()["c"]
    today_in = conn.execute(
        """SELECT COUNT(*) c, COALESCE(SUM(qty),0) q FROM records
           WHERE direction='in' AND date(created_at) = date('now','localtime')"""
    ).fetchone()
    today_out = conn.execute(
        """SELECT COUNT(*) c, COALESCE(SUM(qty),0) q FROM records
           WHERE direction='out' AND date(created_at) = date('now','localtime')"""
    ).fetchone()
    conn.close()
    return {
        "items_total": items_total,
        "alerts": alerts,
        "today_in_cnt": today_in["c"], "today_in_qty": today_in["q"],
        "today_out_cnt": today_out["c"], "today_out_qty": today_out["q"],
    }
