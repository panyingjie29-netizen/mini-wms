"""数据层的核心库存与流水规则测试。"""

import pytest

import db


@pytest.fixture
def item_id(database):
    """建立一条用于库存测试的物料。"""
    database.add_item("A001", "测试刀具", "规格", "把", 10, 5, 8)
    return database.get_item(1)["id"]


def test_add_item_is_listed(database):
    """新增物料可按档案接口查询。"""
    database.add_item("A001", "测试刀具", "", "把", 10, 5)
    assert database.list_items()[0]["name"] == "测试刀具"


def test_initial_stock_creates_in_record(database):
    """期初库存同时更新库存并形成入库流水。"""
    database.add_item("A001", "测试刀具", "", "把", 10, 5, 7)
    assert database.get_item(1)["stock"] == 7
    rows = database.list_records()
    assert len(rows) == 1 and rows[0]["direction"] == "in" and rows[0]["qty"] == 7


def test_inbound_updates_stock_and_record_count(database, item_id):
    """入库增加库存且新增一笔流水。"""
    before = len(database.list_records())
    assert database.do_stock_change(item_id, "in", 3)[0]
    assert database.get_item(item_id)["stock"] == 11
    assert len(database.list_records()) == before + 1


def test_outbound_updates_stock(database, item_id):
    """合法出库减少库存。"""
    assert database.do_stock_change(item_id, "out", 3)[0]
    assert database.get_item(item_id)["stock"] == 5


def test_overdraft_changes_neither_stock_nor_records(database, item_id):
    """超库存出库被拒绝，库存和流水保持不变。"""
    before_records = len(database.list_records())
    ok, message = database.do_stock_change(item_id, "out", 9)
    assert not ok and "库存不足" in message
    assert database.get_item(item_id)["stock"] == 8
    assert len(database.list_records()) == before_records


@pytest.mark.parametrize("qty", [0, -1])
def test_nonpositive_quantity_is_rejected(database, item_id, qty):
    """零和负数数量都不能记账。"""
    assert database.do_stock_change(item_id, "in", qty)[0] is False


def test_delete_item_also_deletes_records(database, item_id):
    """删除物料会清理其历史流水。"""
    database.delete_item(item_id)
    assert database.get_item(item_id) is None
    assert database.list_records() == []
