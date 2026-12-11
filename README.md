# 农田托管调度台

农技员编排托管田块、分配农机与作业时序，各方签收农事后按统一作业计划执行。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              业务模块配置
│   ├── src/views/SoilReviewView.vue     测土筛选与配方采用页
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 田块登记 | `field` | 田块 | 田块编号、面积亩、土壤类型 |
| 农时编排 | `season` | 农时 | 农时名称、起止日期、作物类型 |
| 农机调度 | `machine` | 农机 | 农机编号、农机类型、驾驶员 |
| 作业通知 | `task` | 作业单 | 作业日期、作业类型、田块编号 |
| 耕耘记录 | `tillage` | 耕耘记录 | 作业日期、耕地深度、旋耕次数 |
| 播种记录 | `seed` | 播种记录 | 播种日期、种子品种、播种量斤 |
| 灌溉安排 | `irrigate` | 灌溉安排 | 灌溉日期、灌溉方式、水量方 |
| 施肥记录 | `fertilize` | 施肥记录 | 施肥日期、肥料种类、用量公斤 |
| 植保记录 | `pesticide` | 植保记录 | 施药日期、药剂名称、用量毫升 |
| 收获安排 | `harvest` | 收获安排 | 收获日期、预计产量、收割方式 |
| 烘干批次 | `drying` | 烘干批次 | 批次编号、进粮日期、水分率 |
| 仓储记录 | `storage` | 仓储记录 | 入库日期、仓号柜号、入库重量 |
| 品质检测 | `quality` | 品质检测 | 检测日期、样本编号、检测项目 |
| 变更签收 | `change` | 变更单 | 变更事项、影响田块、生效日期 |
| 田管进度 | `progress` | 田管进度 | 田块编号、当前阶段、完成率 |
| 农事笔记 | `note` | 农事笔记 | 记录日期、田块编号、观察内容 |
| 农技交接 | `handover` | 交接单 | 交出人员、接班农技、遗留事项 |
| 季末计划 | `seasonplan` | 季末计划 | 季度名称、耕种方案、植保方案 |
| 产量记录 | `cropyield` | 产量记录 | 田块编号、实收产量、亩产公斤 |
| 测土配方 | `soil` | 测土配方 | 采样日期、氮含量、磷含量、田块编号、样本编号 |
| 配方采用单 | `adoption` | 配方采用单 | 采用单号、田块编号、采用氮值、采用范围 |
| 测土复查 | `recheck` | 测土复查单 | 复核单号、原采用单号、复测氮值、复核线 |
| 采用履历 | `adoptionlog` | 采用履历 | 采用单号、动作、原采用依据 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 测土采用与复查链路

`/soil-review` 页面按 **田块编号 + 采样日期** 精确定位候选测土，不再按土壤类型模糊猜测。
同名田块（同编号多条登记）、样本（同一样本多次采样）、历史用量（逐笔带采用单号）分开核实。

- 采用单受理后采用依据固定为当时的测土值，是施肥岗唯一可追查的凭据。
- 迟到复测超过复核线时，新申请必须先复核，不能借用旧值；已受理的原单可由主管放行，
  在原采用范围内办完后，施肥确认回写复查台账，两处引用同一份采用依据。
- 也可现场确认未施用、交回料袋后暂停原资格，并从原单发起复核，暂停期间实际用肥被拦截。
- 实际用肥只从采用单进入（`POST /api/business/fertilize-submit`）；应答中断后按原编号恢复，
  同一采用单不会新起一笔。`GET /api/business/soil-trace/{采用单号或施肥登记编号}` 分别返回
  原采用凭据、实际施肥范围、需要复核的新结果。

链路验收脚本：`cd backend && .venv/bin/python tests_soil_flow.py`（使用临时库，不碰运行数据）。
