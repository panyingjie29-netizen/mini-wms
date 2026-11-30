# MiniWMS — 刀具物料出入库管理系统

一个基于 Flask + SQLite 的刀具物料出入库管理系统，专为小微机加工车间的手工台账痛点设计。

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Flask](https://img.shields.io/badge/Flask-3.0%2B-green)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## 为什么做这个

在常州悍狮霸数控刀具有限公司实习期间，刀具物料的出入库和库存台账全靠手工 Excel 维护：每次领用要翻多张表格核对库存，月底盘点常常发现流水和库存对不上，补货也只能凭经验估算。这套系统把"物料档案 → 出入库流水 → 库存校验 → 补货预警 → ABC 分类"这条链路用代码跑通，把日常查库存、看预警、导报表的操作变成几次点击。项目定位是教学型/个人实战型，不是生产级 WMS。

---

## 功能特性

- **物料档案 CRUD**：增删改查物料基本信息（编码、名称、规格、单位、单价、安全库存）
- **出入库流水**：每次出库/入库都生成带时间戳的流水记录，库存与流水双写互校
- **负库存拦截**：出库数量超过当前库存时，服务端拒绝并返回中文错误提示
- **补货预警**：自动列出当前库存低于安全库存的物料，显示缺口数量
- **ABC 帕累托分类**：按出库金额（数量 × 单价）累计排序，自动划分 A/B/C 三类
- **Excel 批量导入导出**：支持下载导入模板、批量导入物料档案、导出当前库存快照
- **仪表盘**：首页展示物料总数、预警数量、今日出入库笔数与数量，以及最近流水

---

## 界面预览

![仪表盘](docs/screenshot-dashboard.png)

![物料列表](docs/screenshot-items.png)

![ABC 分析](docs/screenshot-abc.png)

（截图待补充：运行 `python seed.py && python app.py` 后自行截图替换 `docs/` 目录下的占位文件）

---

## 快速开始

```bash
git clone https://github.com/panyingjie29-netizen/mini-wms.git
cd mini-wms
python -m venv venv
# Linux/macOS
source venv/bin/activate
# Windows
venv\Scripts\activate

pip install -r requirements.txt

python seed.py      # 可选：写入 12 条刀具演示数据
python app.py       # 访问 http://127.0.0.1:5000
```

运行测试：

```bash
pip install pytest
pytest -q
```

---

## 数据模型说明

```
items（物料档案）
─────────────────────────────────────────────────────
id | code | name | spec | unit | price | safe_stock | stock | created_at

records（出入库流水）
─────────────────────────────────────────────────────
id | item_id → items.id | direction(in/out) | qty | note | created_at

users（预留，当前未启用）
─────────────────────────────────────────────────────
id | username | password_hash | created_at
```

**设计取舍**：库存不单独建表，而是在 `items.stock` 字段上维护，每次出入库同时写 `records` 流水，两张表可互相校验（流水累计 = 当前库存）。这样查询库存只需读一个字段，不必每次聚合流水，代价是必须在事务内同步更新两处。单机 SQLite 场景下没有并发写冲突，这个取舍是合理的。

---

## ABC 分类算法说明

ABC 分类是库存管理教材中的经典方法（帕累托 80/20 法则的变体）。本系统按"出库金额 = 出库数量 × 单价"对所有物料从高到低排序，累计占比前 70% 的物料归为 A 类（重点管控），70%～90% 归为 B 类（常规管控），剩余归为 C 类（简化管控）。这样管理者的精力自然集中在价值最高的少数品种上，而不是均摊到所有物料。阈值 70/90 来自《物流管理》教材中的常用参考值，实际业务中可按需调整。

---

## 项目结构

```
mini-wms/
├── db.py               # 数据层：建表、CRUD、出入库事务
├── analysis.py         # 分析层：低库存预警、ABC 分类、仪表盘统计
├── excel_io.py         # Excel 层：库存导出、物料批量导入、模板生成
├── app.py              # Flask 应用工厂，12 条路由
├── seed.py             # 演示数据：12 种刀具物料 + 出库流水（幂等）
├── requirements.txt    # 生产依赖：flask>=3.0、openpyxl>=3.1
├── .gitignore
├── README.md
├── templates/
│   ├── base.html       # 导航栏、flash 消息区块
│   ├── index.html      # 仪表盘
│   ├── items.html      # 物料列表（支持关键词搜索）
│   ├── item_form.html  # 新增/编辑物料表单
│   ├── stock.html      # 出入库操作页
│   ├── records.html    # 流水查询（支持物料/方向过滤）
│   └── abc.html        # ABC 分类分析页
├── static/
│   └── style.css       # 手写 CSS，无 CDN 依赖
└── tests/
    ├── conftest.py     # pytest fixture：临时数据库隔离
    ├── test_db.py      # 数据层 7 个用例
    └── test_analysis.py# 分析层 3 个用例（含零除边界）
```

---

## 已知限制 / Roadmap

**当前限制（如实说明）：**

- **单机 SQLite，无并发控制**：多用户同时写入可能出现数据竞争，不适合生产部署
- **无登录鉴权**：`users` 表结构已预留但未实现，当前任何人打开页面均可操作
- **无多仓库支持**：所有物料共享一个库存空间，无法区分不同仓位或仓库
- **无条码扫描**：出入库需手动选择物料和填写数量

**Roadmap（计划但未实现）：**

1. 接入 Flask-Login，实现用户登录与权限控制
2. 支持扫码枪输入（监听键盘事件自动填入物料编码）
3. 增加月度周转率报表（周转次数 = 出库总量 / 平均库存）

---

## License

MIT © 潘英杰
