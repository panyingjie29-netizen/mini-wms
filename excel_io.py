"""
excel_io.py —— Excel 导入/导出
================================
导出：把当前库存快照导出为 .xlsx（openpyxl 写文件）。
导入：按固定模板批量新增物料档案。

模板列（第 1 行表头，第 2 行起为数据）：
    物料编码 | 物料名称 | 规格 | 单位 | 单价 | 安全库存 | 期初库存
"""

from pathlib import Path

from openpyxl import Workbook, load_workbook

from db import add_item, list_items


def export_stock(xlsx_path="库存快照.xlsx"):
    """导出当前库存快照，返回导出的条数。"""
    items = list_items()
    wb = Workbook()
    ws = wb.active
    ws.title = "库存快照"
    ws.append(["物料编码", "名称", "规格", "单位", "单价", "安全库存", "当前库存", "是否预警"])
    for it in items:
        ws.append([
            it["code"], it["name"], it["spec"], it["unit"],
            it["price"], it["safe_stock"], it["stock"],
            "是" if it["stock"] < it["safe_stock"] else "否",
        ])
    wb.save(xlsx_path)
    return len(items)


def import_items(xlsx_path):
    """
    批量导入物料。
    返回 (成功条数, 跳过条数, 错误信息列表)。
    跳过条件：编码为空、编码已存在（编码是唯一键）、安全库存/期初库存不是非负整数。
    """
    wb = load_workbook(xlsx_path, data_only=True)
    ws = wb.active
    existing_codes = {it["code"] for it in list_items()}

    ok, skipped, errors = 0, 0, []
    for row in ws.iter_rows(min_row=2, values_only=True):
        # 空行直接结束
        if not row or not row[0]:
            continue
        code, name, spec, unit, price, safe_stock, first_stock = row[:7]

        if not code or str(code).strip() in existing_codes:
            skipped += 1
            errors.append(f"编码 {code} 为空或已存在，跳过")
            continue
        try:
            price = float(price or 0)
            safe_stock = int(safe_stock or 0)
            first_stock = int(first_stock or 0)
            assert safe_stock >= 0 and first_stock >= 0 and price >= 0
        except (ValueError, TypeError, AssertionError):
            skipped += 1
            errors.append(f"编码 {code} 的数值列不合法（需为非负数字），跳过")
            continue

        add_item(
            code=str(code).strip(),
            name=str(name or "").strip(),
            spec=str(spec or "").strip(),
            unit=str(unit or "把").strip(),
            price=price,
            safe_stock=safe_stock,
            first_stock=first_stock,
        )
        existing_codes.add(str(code).strip())
        ok += 1

    return ok, skipped, errors


def make_template(xlsx_path="物料导入模板.xlsx"):
    """生成一个带示例数据的导入模板。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "物料清单"
    ws.append(["物料编码", "物料名称", "规格", "单位", "单价", "安全库存", "期初库存"])
    ws.append(["T001", "外圆车刀", "CL25×25", "把", 45.0, 20, 100])
    ws.append(["T002", "立铣刀", "Φ10×50", "把", 68.0, 15, 60])
    ws.append(["T003", "麻花钻头", "Φ8×120", "支", 12.5, 50, 300])
    wb.save(xlsx_path)
    return xlsx_path
