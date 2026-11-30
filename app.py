"""MiniWMS Flask Web 应用：提供档案、库存、流水与分析页面。"""

import os
import logging
import sqlite3
import tempfile
import zipfile
from datetime import date

from flask import Blueprint, Flask, after_this_request, flash, redirect, render_template, request, send_file, url_for
from openpyxl.utils.exceptions import InvalidFileException
from werkzeug.utils import secure_filename

import analysis
import db
import excel_io

web = Blueprint("web", __name__)


def create_app(test_config=None):
    """创建应用并初始化数据库。"""
    app = Flask(__name__)
    app.config.from_mapping(SECRET_KEY="mini-wms-local-demo", MAX_CONTENT_LENGTH=10 * 1024 * 1024)
    if test_config:
        app.config.update(test_config)
    db.init_db()
    app.register_blueprint(web)
    return app


@web.get("/")
def index():
    """显示运营概览、预警和最近流水。"""
    return render_template("index.html", stats=analysis.dashboard_stats(),
                           alerts=analysis.low_stock_items(), records=db.list_records()[:10])


@web.get("/items")
def items():
    """显示物料列表和搜索结果。"""
    keyword = request.args.get("q", "").strip()
    return render_template("items.html", items=db.list_items(keyword), q=keyword)


@web.route("/items/new", methods=["GET", "POST"])
def item_new():
    """新增物料档案。"""
    if request.method == "GET":
        return render_template("item_form.html", item=None)
    values, error = parse_item_form(request.form, include_stock=True)
    if error:
        flash(error, "error")
        return redirect(url_for("web.item_new"))
    try:
        db.add_item(**values)
    except sqlite3.IntegrityError:
        flash("物料编码已存在，请使用其他编码。", "error")
        return redirect(url_for("web.item_new"))
    flash("物料已新增。", "success")
    return redirect(url_for("web.items"))


@web.route("/items/<int:item_id>/edit", methods=["GET", "POST"])
def item_edit(item_id):
    """编辑已有物料档案。"""
    item = db.get_item(item_id)
    if item is None:
        flash("物料不存在。", "error")
        return redirect(url_for("web.items"))
    if request.method == "GET":
        return render_template("item_form.html", item=item)
    values, error = parse_item_form(request.form, include_stock=False)
    if error:
        flash(error, "error")
        return redirect(url_for("web.item_edit", item_id=item_id))
    try:
        db.update_item(item_id, **values)
    except sqlite3.IntegrityError:
        flash("物料编码已被其他物料使用。", "error")
        return redirect(url_for("web.item_edit", item_id=item_id))
    flash("物料资料已更新。", "success")
    return redirect(url_for("web.items"))


@web.post("/items/<int:item_id>/delete")
def item_delete(item_id):
    """删除物料及其历史流水。"""
    if db.get_item(item_id) is None:
        flash("物料不存在。", "error")
    else:
        db.delete_item(item_id)
        flash("物料及相关流水已删除。", "success")
    return redirect(url_for("web.items"))


@web.get("/stock")
def stock():
    """显示出入库操作表单。"""
    return render_template("stock.html", items=db.list_items())


@web.post("/stock")
def stock_change():
    """校验并执行库存变更。"""
    item_id, qty, direction = parse_stock_form(request.form)
    if item_id is None or qty is None or direction is None:
        flash("请选择有效物料和方向，并输入正整数数量。", "error")
    else:
        ok, message = db.do_stock_change(item_id, direction, qty, request.form.get("note", "").strip())
        flash(message, "success" if ok else "error")
    return redirect(url_for("web.stock"))


@web.get("/records")
def records():
    """按物料和方向筛选流水。"""
    item_id, direction = record_filters(request.args)
    return render_template("records.html", records=db.list_records(item_id, direction),
                           items=db.list_items(), selected_item=item_id or "", direction=direction or "")


@web.get("/abc")
def abc():
    """显示 ABC 出库金额分类。"""
    details, summary = analysis.abc_analysis()
    return render_template("abc.html", details=details, summary=summary)


@web.get("/export")
def export():
    """生成并下载库存快照，响应完成后清理临时文件。"""
    path = create_temp_file()
    excel_io.export_stock(path)
    remove_after_response(path, "清理临时导出文件失败")
    return send_file(path, as_attachment=True, download_name=f"库存快照_{date.today():%Y%m%d}.xlsx")


@web.get("/template")
def template():
    """生成并下载物料导入模板。"""
    path = create_temp_file()
    excel_io.make_template(path)
    remove_after_response(path, "清理临时模板失败")
    return send_file(path, as_attachment=True, download_name="物料导入模板.xlsx")


@web.post("/import")
def import_file():
    """安全接收 xlsx 并导入物料。"""
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename:
        flash("请选择要导入的 Excel 文件。", "error")
        return redirect(url_for("web.items"))
    safe_name = secure_filename(uploaded.filename)
    if not safe_name.lower().endswith(".xlsx"):
        flash("仅支持 .xlsx 格式文件。", "error")
        return redirect(url_for("web.items"))
    return import_uploaded_file(uploaded)


def import_uploaded_file(uploaded):
    """保存上传内容、导入数据并清理临时文件。"""
    path = create_temp_file()
    try:
        uploaded.save(path)
        ok, skipped, errors = excel_io.import_items(path)
        flash(f"导入完成：成功 {ok} 条，跳过 {skipped} 条。", "success" if not skipped else "error")
        for error in errors[:10]:
            flash(error, "error")
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, InvalidFileException) as exc:
        flash(f"文件无法读取，请检查模板格式：{exc}", "error")
    finally:
        delete_temp_file(path, "清理导入临时文件失败")
    return redirect(url_for("web.items"))


def create_temp_file():
    """在系统临时目录创建 xlsx 文件。"""
    handle, path = tempfile.mkstemp(suffix=".xlsx")
    os.close(handle)
    return path


def remove_after_response(path, message):
    """注册响应结束后的临时文件清理回调。"""
    @after_this_request
    def remove_temp(response):
        """删除本次请求生成的临时文件。"""
        delete_temp_file(path, message)
        return response


def delete_temp_file(path, message):
    """删除临时文件并记录清理失败。"""
    try:
        os.remove(path)
    except OSError:
        logging.getLogger(__name__).exception(message)


def parse_item_form(form, include_stock):
    """解析档案表单，返回数据库参数及中文错误。"""
    code, name = form.get("code", "").strip(), form.get("name", "").strip()
    if not code or not name:
        return None, "物料编码和名称不能为空。"
    try:
        price = float(form.get("price", ""))
        safe_stock = parse_nonnegative_int(form.get("safe_stock", ""))
        first_stock = parse_nonnegative_int(form.get("first_stock", "0")) if include_stock else 0
        if price < 0:
            raise ValueError
    except (ValueError, TypeError):
        return None, "单价须为非负数字，库存须为非负整数。"
    values = dict(code=code, name=name, spec=form.get("spec", "").strip(),
                  unit=form.get("unit", "把").strip() or "把", price=price, safe_stock=safe_stock)
    if include_stock:
        values["first_stock"] = first_stock
    return values, None


def parse_nonnegative_int(value):
    """仅接受非负整数输入。"""
    if not value or not value.isdecimal():
        raise ValueError("须为非负整数")
    return int(value)


def parse_stock_form(form):
    """校验库存操作的物料、方向和数量。"""
    try:
        item_id = int(form.get("item_id", ""))
        qty = parse_nonnegative_int(form.get("qty", ""))
        if qty <= 0 or db.get_item(item_id) is None:
            raise ValueError
    except (ValueError, TypeError):
        return None, None, None
    direction = form.get("direction")
    return (item_id, qty, direction) if direction in ("in", "out") else (None, None, None)


def record_filters(args):
    """将查询参数转换为有效的流水筛选条件。"""
    try:
        item_id = int(args.get("item_id", "")) if args.get("item_id") else None
    except ValueError:
        item_id = None
    direction = args.get("direction")
    return item_id, direction if direction in ("in", "out") else None


if __name__ == "__main__":
    create_app().run(debug=True, port=5000)
