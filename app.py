"""
app.py —— Flask 应用入口
========================
采用应用工厂模式（create_app），方便测试时传入 test_config 覆盖配置。
路由职责：接收 HTTP 请求 → 调用 db/analysis/excel_io 层 → 渲染模板或重定向。
异常处理策略：sqlite3.IntegrityError（编码重复）和业务校验错误均转为中文 flash，
不向用户暴露 500 错误页面。
"""

import os
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, send_file, after_this_request,
)
from werkzeug.utils import secure_filename

import db as db_module
from db import (
    init_db, list_items, get_item, add_item, update_item,
    delete_item, do_stock_change, list_records,
)
from analysis import low_stock_items, abc_analysis, dashboard_stats
from excel_io import export_stock, import_items, make_template


def create_app(test_config=None):
    """应用工厂：创建并配置 Flask 实例。"""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-miniwms-2024")

    if test_config is not None:
        # 测试时可传入 {"DB_PATH": tmp_path / "wms.db"} 覆盖数据库路径
        if "DB_PATH" in test_config:
            db_module.DB_PATH = test_config["DB_PATH"]

    # 建表（幂等）
    init_db()

    # ── 仪表盘 ────────────────────────────────────────────────
    @app.route("/")
    def index():
        """仪表盘：总数统计 + 低库存预警 + 最近 10 条流水。"""
        stats = dashboard_stats()
        alerts = low_stock_items()
        recent = list_records()[:10]
        return render_template("index.html", stats=stats, alerts=alerts, recent=recent)

    # ── 物料档案 ──────────────────────────────────────────────
    @app.route("/items")
    def items_list():
        """物料列表，支持 ?q= 关键词搜索。"""
        q = request.args.get("q", "").strip()
        items = list_items(keyword=q)
        return render_template("items.html", items=items, q=q)

    @app.route("/items/new", methods=["GET", "POST"])
    def item_new():
        """新增物料。"""
        if request.method == "POST":
            err = _validate_item_form(request.form, is_new=True)
            if err:
                flash(err, "error")
                return render_template("item_form.html", item=None, form=request.form)
            try:
                add_item(
                    code=request.form["code"].strip(),
                    name=request.form["name"].strip(),
                    spec=request.form.get("spec", "").strip(),
                    unit=request.form.get("unit", "把").strip(),
                    price=float(request.form["price"]),
                    safe_stock=int(request.form["safe_stock"]),
                    first_stock=int(request.form.get("first_stock") or 0),
                )
                flash("物料新增成功", "success")
                return redirect(url_for("items_list"))
            except sqlite3.IntegrityError:
                flash(f"物料编码 {request.form['code'].strip()!r} 已存在，请换一个编码", "error")
                return render_template("item_form.html", item=None, form=request.form)
        return render_template("item_form.html", item=None, form={})

    @app.route("/items/<int:item_id>/edit", methods=["GET", "POST"])
    def item_edit(item_id):
        """编辑物料基本信息（不修改库存）。"""
        item = get_item(item_id)
        if item is None:
            flash("物料不存在", "error")
            return redirect(url_for("items_list"))
        if request.method == "POST":
            err = _validate_item_form(request.form, is_new=False)
            if err:
                flash(err, "error")
                return render_template("item_form.html", item=item, form=request.form)
            try:
                update_item(
                    item_id=item_id,
                    code=request.form["code"].strip(),
                    name=request.form["name"].strip(),
                    spec=request.form.get("spec", "").strip(),
                    unit=request.form.get("unit", "把").strip(),
                    price=float(request.form["price"]),
                    safe_stock=int(request.form["safe_stock"]),
                )
                flash("物料更新成功", "success")
                return redirect(url_for("items_list"))
            except sqlite3.IntegrityError:
                flash(f"物料编码 {request.form['code'].strip()!r} 已存在", "error")
                return render_template("item_form.html", item=item, form=request.form)
        return render_template("item_form.html", item=item, form=dict(item))

    @app.route("/items/<int:item_id>/delete", methods=["POST"])
    def item_delete(item_id):
        """删除物料及其全部历史流水。"""
        item = get_item(item_id)
        if item is None:
            flash("物料不存在", "error")
        else:
            delete_item(item_id)
            flash(f"已删除物料 {item['name']}（含历史流水）", "success")
        return redirect(url_for("items_list"))

    # ── 出入库操作 ────────────────────────────────────────────
    @app.route("/stock", methods=["GET", "POST"])
    def stock():
        """出入库操作页。"""
        items = list_items()
        if request.method == "POST":
            item_id_str = request.form.get("item_id", "")
            direction = request.form.get("direction", "")
            qty_str = request.form.get("qty", "")
            note = request.form.get("note", "").strip()

            # 服务端校验
            if not item_id_str.isdigit():
                flash("请选择有效的物料", "error")
                return render_template("stock.html", items=items)
            if direction not in ("in", "out"):
                flash("请选择出库或入库方向", "error")
                return render_template("stock.html", items=items)
            try:
                qty = int(qty_str)
                if qty <= 0:
                    raise ValueError
            except (ValueError, TypeError):
                flash("数量必须是正整数", "error")
                return render_template("stock.html", items=items)

            ok, msg = do_stock_change(int(item_id_str), direction, qty, note)
            if ok:
                flash(msg, "success")
                return redirect(url_for("stock"))
            else:
                flash(msg, "error")
                return render_template("stock.html", items=items)

        return render_template("stock.html", items=items)

    # ── 流水查询 ──────────────────────────────────────────────
    @app.route("/records")
    def records():
        """出入库流水，支持按物料和方向过滤。"""
        item_id = request.args.get("item_id", "")
        direction = request.args.get("direction", "")
        rows = list_records(
            item_id=int(item_id) if item_id.isdigit() else None,
            direction=direction if direction in ("in", "out") else None,
        )
        items = list_items()
        return render_template(
            "records.html", records=rows, items=items,
            sel_item=item_id, sel_dir=direction,
        )

    # ── ABC 分析 ──────────────────────────────────────────────
    @app.route("/abc")
    def abc():
        """ABC 帕累托分类页。"""
        details, summary = abc_analysis()
        return render_template("abc.html", details=details, summary=summary)

    # ── Excel 导出/导入 ───────────────────────────────────────
    @app.route("/export")
    def export():
        """导出当前库存快照为 xlsx，文件名带当天日期。"""
        date_str = datetime.now().strftime("%Y%m%d")
        tmp_dir = tempfile.mkdtemp()
        xlsx_path = os.path.join(tmp_dir, f"库存快照_{date_str}.xlsx")
        export_stock(xlsx_path)

        @after_this_request
        def _cleanup(response):
            """响应发出后删除临时文件。"""
            try:
                os.remove(xlsx_path)
                os.rmdir(tmp_dir)
            except OSError:
                pass
            return response

        return send_file(
            xlsx_path,
            as_attachment=True,
            download_name=f"库存快照_{date_str}.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    @app.route("/template")
    def template_dl():
        """下载空白导入模板。"""
        tmp_dir = tempfile.mkdtemp()
        xlsx_path = os.path.join(tmp_dir, "物料导入模板.xlsx")
        make_template(xlsx_path)

        @after_this_request
        def _cleanup(response):
            try:
                os.remove(xlsx_path)
                os.rmdir(tmp_dir)
            except OSError:
                pass
            return response

        return send_file(
            xlsx_path,
            as_attachment=True,
            download_name="物料导入模板.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    @app.route("/import", methods=["POST"])
    def import_xlsx():
        """接收上传的 xlsx 文件，批量导入物料。"""
        f = request.files.get("file")
        if f is None or not f.filename:
            flash("请选择要上传的文件", "error")
            return redirect(url_for("items_list"))

        filename = secure_filename(f.filename)
        if not filename.lower().endswith(".xlsx"):
            flash("只接受 .xlsx 格式的文件", "error")
            return redirect(url_for("items_list"))

        tmp_dir = tempfile.mkdtemp()
        save_path = os.path.join(tmp_dir, filename)
        try:
            f.save(save_path)
            ok, skipped, errors = import_items(save_path)
            if errors:
                for e in errors[:5]:   # 最多显示 5 条
                    flash(e, "warning")
            flash(f"导入完成：成功 {ok} 条，跳过 {skipped} 条", "success" if ok else "warning")
        finally:
            try:
                os.remove(save_path)
                os.rmdir(tmp_dir)
            except OSError:
                pass

        return redirect(url_for("items_list"))

    return app


# ── 表单校验辅助 ──────────────────────────────────────────────

def _validate_item_form(form, is_new=True):
    """
    校验物料表单，返回错误字符串或 None（通过）。
    is_new 控制是否要求 first_stock 字段。
    """
    code = form.get("code", "").strip()
    name = form.get("name", "").strip()
    if not code:
        return "物料编码不能为空"
    if not name:
        return "物料名称不能为空"
    try:
        price = float(form.get("price", ""))
        if price < 0:
            raise ValueError
    except (ValueError, TypeError):
        return "单价必须是非负数字"
    try:
        safe_stock = int(form.get("safe_stock", ""))
        if safe_stock < 0:
            raise ValueError
    except (ValueError, TypeError):
        return "安全库存必须是非负整数"
    if is_new:
        fs = form.get("first_stock", "0") or "0"
        try:
            if int(fs) < 0:
                raise ValueError
        except (ValueError, TypeError):
            return "期初库存必须是非负整数"
    return None


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, port=5000)
