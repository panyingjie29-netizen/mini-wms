"""演示数据脚本的幂等性和出库流水检查。"""

import analysis
import pytest

def test_seed_is_idempotent_and_records_all_issues(tmp_path, monkeypatch):
    """重复执行不重复建档，计划出库均写入流水且保留低库存样本。"""
    import db
    import seed

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "seed.db")
    seed.main()
    first_item_count = len(db.list_items())
    first_record_count = len(db.list_records())
    with pytest.raises(SystemExit) as exit_info:
        seed.main()
    assert exit_info.value.code == 0
    assert first_item_count == 12
    assert len(db.list_items()) == first_item_count
    assert first_record_count == 22
    assert len(db.list_records()) == first_record_count
    assert len(analysis.low_stock_items()) >= 2
    details, _ = analysis.abc_analysis()
    assert {item["class"] for item in details} == {"A", "B", "C"}
