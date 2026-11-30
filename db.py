"""
db.py —— 数据库层
================
MiniWMS 使用 SQLite 作为存储（Python 内置，无需安装数据库服务），
一共有 3 张表：

1. items   物料档案（一个物料一行：名称、规格、单价、安全库存……）
2. records 出入库流水（每次入库/出库一行：时间、方向、数量、备注）
3. users   预留的登录表（当前版本未启用登录，保留扩展空间）

库存数量不单独建表，而是由 items.stock 字段维护：
入库时 +，出库时 -，每次变动都同步写入 records 流水，
这样"当前库存"和"历史流水"永远可以互相校验（对账）。
"""

import sqlite3
from pathlib import Path

# 数据库文件路径：项目根目录下的 wms.db
DB_PATH = Path(__file__).resolve().parent / "wms.db"


def get_db():
    """每个请求创建一个新的连接，Flask 的 g 对象保证请求结束后关闭。"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    # 让查询结果可以用 row["name"] 这种字典方式访问
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """建表（如果不存在）。幂等：重复执行不会报错、不会丢数据。"""
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS items (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            code        TEXT UNIQUE NOT NULL,   -- 物料编码
            name        TEXT NOT NULL,          -- 物料名称
            spec        TEXT DEFAULT '',        -- 规格（如 Φ10×100）
            unit        TEXT DEFAULT '把',      -- 计量单位
            price       REAL DEFAULT 0,         -- 单价（元）
            safe_stock  INTEGER DEFAULT 0,      -- 安全库存线
            stock       INTEGER DEFAULT 0       -- 当前库存
        );
        CREATE TABLE IF NOT EXISTS records (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id     INTEGER NOT NULL,       -- 关联物料 id
            direction   TEXT NOT NULL,          -- 'in' 入库 / 'out' 出库
            qty         INTEGER NOT NULL,       -- 数量（恒为正数）
            note        TEXT DEFAULT '',       -- 备注（供应商/领用班组等）
            created_at  TEXT DEFAULT (datetime('now', 'localtime'))
        );
        CREATE TABLE IF NOT EXISTS users (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            username       TEXT UNIQUE NOT NULL,
            password_hash  TEXT NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()


# ---------------- 物料档案相关 ----------------

def list_items(keyword=""):
    """按关键字搜索物料（编码/名称模糊匹配），按编码排序。"""
    conn = get_db()
    if keyword:
        rows = conn.execute(
            "SELECT * FROM items WHERE code LIKE ? OR name LIKE ? ORDER BY code",
            (f"%{keyword}%", f"%{keyword}%"),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM items ORDER BY code").fetchall()
    conn.close()
    return rows


def get_item(item_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    conn.close()
    return row


def add_item(code, name, spec, unit, price, safe_stock, first_stock=0):
    """新增物料。first_stock>0 时同时生成一笔初始入库流水。"""
    conn = get_db()
    cur = conn.execute(
        """INSERT INTO items (code, name, spec, unit, price, safe_stock, stock)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (code, name, spec, unit, price, safe_stock, 0),
    )
    item_id = cur.lastrowid
    if first_stock > 0:
        conn.execute(
            "INSERT INTO records (item_id, direction, qty, note) VALUES (?, 'in', ?, ?)",
            (item_id, first_stock, "期初建账"),
        )
        conn.execute("UPDATE items SET stock = ? WHERE id = ?", (first_stock, item_id))
    conn.commit()
    conn.close()


def update_item(item_id, code, name, spec, unit, price, safe_stock):
    conn = get_db()
    conn.execute(
        """UPDATE items SET code=?, name=?, spec=?, unit=?, price=?, safe_stock=?
           WHERE id=?""",
        (code, name, spec, unit, price, safe_stock, item_id),
    )
    conn.commit()
    conn.close()


def delete_item(item_id):
    conn = get_db()
    # 连同该物料的历史流水一起删除，避免留下"孤儿流水"
    conn.execute("DELETE FROM records WHERE item_id = ?", (item_id,))
    conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()


# ---------------- 出入库相关 ----------------

def do_stock_change(item_id, direction, qty, note=""):
    """
    核心业务：入库/出库。
    规则：
      1. 数量必须是正整数；
      2. 出库不允许超过当前库存（负库存在世界里不存在）；
      3. 库存变动与流水写入放在同一个事务里，保证账实一致。
    返回 (成功?, 提示信息)。
    """
    if direction not in ("in", "out"):
        return False, "方向参数错误"
    if not isinstance(qty, int) or qty <= 0:
        return False, "数量必须是正整数"

    conn = get_db()
    item = conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if item is None:
        conn.close()
        return False, "物料不存在"

    if direction == "out" and qty > item["stock"]:
        conn.close()
        return False, f"库存不足：当前库存 {item['stock']}，无法出库 {qty}"

    new_stock = item["stock"] + qty if direction == "in" else item["stock"] - qty
    conn.execute("UPDATE items SET stock=? WHERE id=?", (new_stock, item_id))
    conn.execute(
        "INSERT INTO records (item_id, direction, qty, note) VALUES (?, ?, ?, ?)",
        (item_id, direction, qty, note),
    )
    conn.commit()
    conn.close()
    return True, f"{'入库' if direction == 'in' else '出库'}成功，当前库存 {new_stock}"


def list_records(item_id=None, direction=None):
    """流水查询，支持按物料/方向过滤，按时间倒序。"""
    conn = get_db()
    sql = """
        SELECT r.*, i.code, i.name, i.unit
        FROM records r JOIN items i ON r.item_id = i.id
    """
    cond, params = [], []
    if item_id:
        cond.append("r.item_id = ?")
        params.append(item_id)
    if direction:
        cond.append("r.direction = ?")
        params.append(direction)
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    sql += " ORDER BY r.id DESC"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows
