# MiniWMS — 刀具物料出入库管理系统

一个基于 Flask + SQLite 的轻量级刀具物料出入库管理 Demo，覆盖物料档案、库存变更与补货分析。

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white) ![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask) ![License](https://img.shields.io/badge/License-MIT-green.svg)

## 为什么做这个

作者潘英杰，常州大学物流管理专业大四学生。在常州悍狮霸数控刀具有限公司担任物流规划助理实习期间，接触到刀具物料的仓储、出入库和配送衔接。日常手工台账与 Excel 记录让查找和对账耗时较多。回校后用 Flask 实现这个教学型小系统，串起物料档案、出入库流水、库存校验、补货预警和 ABC 分类。

## 功能特性

- 物料档案新增、查询、编辑和删除
- 入库、出库及完整流水查询
- 超库存出库拦截，库存与流水在事务中同步
- 低库存补货预警
- 按出库金额进行 ABC 帕累托分类
- Excel 物料批量导入与库存快照导出
- 今日出入库和物料概况仪表盘

## 界面预览

![仪表盘](docs/screenshot-dashboard.png)

![物料档案](docs/screenshot-items.png)

![ABC 分析](docs/screenshot-abc.png)

（截图待补充：运行后自行截图替换）

## 快速开始

```bash
git clone <仓库地址>
cd mini-wms
python -m venv venv && source venv/bin/activate
# Windows: venv\Scripts\activate
pip install -r requirements.txt
python seed.py      # 可选：灌入演示数据
python app.py       # 访问 http://127.0.0.1:5000
```

开发测试可另行安装 `pytest`，然后运行 `pytest -q`。

## 数据模型

```text
items   物料档案与当前库存（stock）
  │ item_id
  └──────── records   每次入库/出库的方向、数量、备注和时间
```

库存字段便于快速读取当前结存，流水保留变动历史。库存更新与流水新增在同一事务中提交，可通过流水核对库存变化；物料删除时同时清除相关流水。`users` 仅预留账号名与密码摘要字段，当前没有登录功能。

## ABC 分类算法

系统将每种物料的出库数量乘以当前单价，按出库金额降序排列并计算累计占比。累计占比前 70% 归为 A 类，70% 至 90% 归为 B 类，其余为 C 类。70/90 分界是库存管理中常见的帕累托分类教学口径，具体阈值可随管理目标调整。

## 项目结构

```text
mini-wms/
├── app.py                 Flask 应用与页面路由
├── db.py                  SQLite 数据层
├── analysis.py            补货预警与 ABC 分析
├── excel_io.py            Excel 导入导出
├── seed.py                幂等演示数据脚本
├── requirements.txt       运行依赖
├── .gitignore             Git 忽略项
├── README.md              项目说明
├── templates/             Jinja2 页面
├── static/style.css       手写样式
└── tests/                  pytest 测试
```

## 已知限制与 Roadmap

- 单机 SQLite，未实现并发控制或多用户数据隔离
- 无登录鉴权；`users` 表仅预留，当前未实现
- 不支持多仓库和条码扫描
- Roadmap：接入 Flask-Login、支持扫码枪输入、增加月度库存周转率报表

## License

MIT，详见 [LICENSE](LICENSE)。
