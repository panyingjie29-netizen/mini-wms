"""pytest fixtures：为每项测试提供相互隔离的临时数据库。"""

import pytest

import db


@pytest.fixture
def database(tmp_path, monkeypatch):
    """将数据库路径切换到本测试的临时目录并初始化表结构。"""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test_wms.db")
    db.init_db()
    return db


@pytest.fixture
def app(tmp_path, monkeypatch):
    """创建使用独立临时数据库的 Flask 测试应用。"""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "web_wms.db")
    from app import create_app
    application = create_app({"TESTING": True, "SECRET_KEY": "test"})
    return application
