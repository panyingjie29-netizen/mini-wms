"""
tests/test_db.py —— db.py 单元测试
=====================================
覆盖 7 个关键用例，确保数据层行为符合业务规则。
"""

import pytest
from db import (
    add_item, list_items, get_item, delete_item,
    do_stock_change, list_records,
)


def _new_item(**kwargs):
    """快捷创建一条物料，返回 item_id。"""
    defaults = dict(
        code="T001", name="测试车刀", spec="CL25×25",
        unit="把", price=50.0, safe_stock=10, first_stock=0,
    )
    defaults.update(kwargs)
    add_item(**defaults)
    items = list_items()
    return items[0]["id"]


# ── 1. 新增物料后能查到 ──────────────────────────────────────
def test_add_and_list(tmp_db):
    add_item("T001", "外圆车刀", "CL25×25", "把", 45.0, 20, 0)
    items = list_items()
    assert len(items) == 1
    assert items[0]["code"] == "T001"
    assert items[0]["name"] == "外圆车刀"


# ── 2. 期初库存 >0 时自动生成入库流水，stock 正确 ───────────
def test_first_stock_creates_record(tmp_db):
    add_item("T001", "外圆车刀", "CL25×25", "把", 45.0, 20, 100)
    item = list_items()[0]
    assert item["stock"] == 100
    records = list_records(item_id=item["id"])
    assert len(records) == 1
    assert records[0]["direction"] == "in"
    assert records[0]["qty"] == 100


# ── 3. 入库后库存增加，流水条数 +1 ──────────────────────────
def test_stock_in(tmp_db):
    item_id = _new_item(first_stock=50)
    ok, _ = do_stock_change(item_id, "in", 30)
    assert ok
    item = get_item(item_id)
    assert item["stock"] == 80
    # 流水：期初 1 笔 + 入库 1 笔 = 2 笔
    assert len(list_records(item_id=item_id)) == 2


# ── 4. 出库后库存减少 ────────────────────────────────────────
def test_stock_out(tmp_db):
    item_id = _new_item(first_stock=50)
    ok, _ = do_stock_change(item_id, "out", 20)
    assert ok
    item = get_item(item_id)
    assert item["stock"] == 30


# ── 5. 出库超库存被拒绝，库存和流水均无变化（关键用例）────────
def test_stock_out_exceeds(tmp_db):
    item_id = _new_item(first_stock=10)
    ok, msg = do_stock_change(item_id, "out", 11)
    assert not ok
    assert "库存不足" in msg
    # 库存不变
    assert get_item(item_id)["stock"] == 10
    # 流水只有期初那 1 笔
    assert len(list_records(item_id=item_id)) == 1


# ── 6. 数量为 0 或负数被拒绝 ─────────────────────────────────
@pytest.mark.parametrize("bad_qty", [0, -1, -100])
def test_invalid_qty(tmp_db, bad_qty):
    item_id = _new_item(first_stock=50)
    ok, msg = do_stock_change(item_id, "in", bad_qty)
    assert not ok
    assert "正整数" in msg


# ── 7. 删除物料会连带删除其流水 ──────────────────────────────
def test_delete_cascades(tmp_db):
    item_id = _new_item(first_stock=20)
    do_stock_change(item_id, "out", 5)
    # 删除前有 2 条流水
    assert len(list_records(item_id=item_id)) == 2
    delete_item(item_id)
    assert list_items() == []
    assert list_records(item_id=item_id) == []
