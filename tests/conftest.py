"""
tests/conftest.py —— pytest 公共 fixture
=========================================
核心 fixture：每个测试用独立的临时数据库，测试结束后自动清理，
不会污染项目根目录下的 wms.db。
"""

import pytest
import db as db_module
from db import init_db
from app import create_app


@pytest.fixture(autouse=False)
def tmp_db(tmp_path, monkeypatch):
    """
    把 db.DB_PATH 重定向到 tmp_path 下的临时数据库。
    autouse=False：只有显式声明该 fixture 的测试才会用它。
    """
    test_db = tmp_path / "test_wms.db"
    monkeypatch.setattr(db_module, "DB_PATH", test_db)
    init_db()
    yield test_db
    # tmp_path 由 pytest 自动清理，无需手动删除


@pytest.fixture
def app(tmp_path, monkeypatch):
    test_db = tmp_path / "app_test.db"
    monkeypatch.setattr(db_module, "DB_PATH", test_db)
    app = create_app({"DB_PATH": test_db})
    app.config["TESTING"] = True
    return app
