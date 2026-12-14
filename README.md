# 专利申请材料分拣台

本地文本分类模型根据标注样本判断申请材料的技术领域与审查重点，低置信度预测交给代理师复核。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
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

健康检查：`curl http://127.0.0.1:8140/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5313/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8140`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 申请案 | `case` | 申请案 | 申请编号、发明名称、申请人 |
| 技术领域 | `domain` | 技术领域 | 领域编号、领域名称、上位领域 |
| 模型版本 | `model` | 模型版本 | 模型编号、模型名称、训练样本数 |
| 标注样本 | `labelsample` | 标注样本 | 样本编号、申请编号、标注领域 |
| 预测记录 | `predict` | 预测记录 | 预测编号、申请编号、模型编号 |
| 相近申请 | `similar` | 相近申请 | 相近编号、申请编号、参照申请 |
| 代理师复核 | `review` | 复核单 | 复核单号、预测编号、复核结论 |
| 兜底规则 | `fallback` | 兜底规则 | 规则编号、规则名称、触发条件 |
| 置信度记录 | `confidence` | 置信度 | 记录编号、预测编号、置信度值 |
| 审查建议 | `advice` | 审查建议 | 建议编号、申请编号、建议要点 |
| 知识条目 | `knowledge` | 知识条目 | 知识编号、领域编号、条目内容 |
| 反馈回流 | `feedback` | 反馈单 | 反馈单号、预测编号、反馈内容 |
| 权利要求 | `claim` | 权利要求 | 要求编号、申请编号、要求类型 |
| 现有技术 | `prior` | 现有技术 | 现有编号、申请编号、公开号 |
| 期限提醒 | `deadline` | 期限提醒 | 提醒编号、申请编号、期限类型 |
| 评估批次 | `evalbatch` | 评估批次 | 评估编号、模型编号、评估样本数 |
| 分拣指标 | `metric` | 分拣指标 | 指标编号、统计周期、分拣总量 |
| 疑难升级 | `escalate` | 升级单 | 升级单号、复核单号、升级原因 |
| 交接签收 | `handover` | 交接单 | 交接单号、交班人、接班人 |
| 审阅日志 | `audit` | 审阅日志 | 日志编号、操作对象、操作类型 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 工作台使用

分类器在本机用带标签的反馈样本构建 TF-IDF 向量，按余弦相似度寻找邻近样本。样本不足或类别分数接近时转人工复核，复核记录会进入后续预测。无需模型密钥。
