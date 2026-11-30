"""关键页面、表单错误和 Excel 端点的集成检查。"""

from io import BytesIO


def test_routes_and_invalid_stock_submission(app):
    """主要页面可打开，非法数量会提示而不是返回服务器错误。"""
    import db

    client = app.test_client()
    for path in ["/", "/items", "/items/new", "/stock", "/records", "/abc"]:
        assert client.get(path).status_code == 200
    created = client.post("/items/new", data={
        "code": "WEB001", "name": "页面测试物料", "spec": "S", "unit": "把",
        "price": "12.5", "safe_stock": "2", "first_stock": "4",
    })
    assert created.status_code == 302
    item = db.list_items()[0]
    assert client.get(f"/items/{item['id']}/edit").status_code == 200
    edited = client.post(f"/items/{item['id']}/edit", data={
        "code": "WEB001", "name": "修改后物料", "spec": "S", "unit": "把",
        "price": "15", "safe_stock": "2",
    })
    assert edited.status_code == 302
    assert db.get_item(item["id"])["name"] == "修改后物料"
    assert client.post(f"/items/{item['id']}/delete").status_code == 302
    assert db.get_item(item["id"]) is None
    response = client.post("/stock", data={"item_id": "999", "direction": "out", "qty": "x"})
    assert response.status_code == 200
    assert "数量必须是正整数" in response.get_data(as_text=True)


def test_excel_downloads_and_upload_validation(app):
    """模板、快照可下载，非 xlsx 上传被拒绝且安全跳转。"""
    client = app.test_client()
    for path in ["/template", "/export"]:
        response = client.get(path)
        assert response.status_code == 200
        assert response.data[:2] == b"PK"
    response = client.post("/import", data={"file": (BytesIO(b"bad"), "bad.csv")})
    assert response.status_code == 302
    page = client.get(response.location).get_data(as_text=True)
    assert "只接受 .xlsx 格式的文件" in page


def test_template_can_be_uploaded_back(app):
    """下载的导入模板可直接回传并成功创建物料。"""
    import db

    client = app.test_client()
    template = client.get("/template").data
    response = client.post("/import", data={"file": (BytesIO(template), "template.xlsx")})
    assert response.status_code == 302
    assert len(db.list_items()) == 3
    assert db.get_item(db.list_items()[0]["id"])["stock"] > 0
