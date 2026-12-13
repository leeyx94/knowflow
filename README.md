# 知序 · KnowFlow

让经验成为下一次的答案。面向研发支持场景的知识管理与 AI 应用学习项目。

React + TypeScript · FastAPI · SQLite · Markdown

![KnowFlow 知识空间界面](docs/images/overview.png)

## 为什么做这个项目

研发支持中的重复提问，往往与资料分散、操作说明不完整和知识更新滞后有关。KnowFlow 从可维护的文档管理开始，逐步建设“知识检索—有据问答—未解决反馈—知识改进”的闭环。

这是一个借助 AI 辅助开发的个人学习项目。仓库记录实际实现、验证和后续迭代；当前版本不代表已经完成企业级 AI 交付，也不使用任何前公司的内部资料。

## 当前进度

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| Week 1 | 文档管理前后端、版本检查、10 篇模拟资料 | 已完成并本地验证 |
| Week 2 | 文档分段、向量检索、检索结果检查 | 计划中 |
| Week 3 | 带来源引用的问答与证据不足处理 | 计划中 |
| Week 4 | 问题澄清、模拟工单工具调用 | 计划中 |
| Week 5–7 | 反馈闭环、评测、权限与交付说明 | 计划中 |

[本地验证记录](docs/验证记录.md) · [第一周学习指南](docs/第一周学习指南.md) · [接口说明](docs/接口与数据说明.md) · [迭代记录](CHANGELOG.md)

第一周版本：真实可运行的 React 前端、FastAPI 后端、SQLite 文档存储，以及 10 篇自编模拟研发知识。先跑通数据流，第二周再加向量检索与带引用问答。

## 已完成

- 文档列表、正文阅读、关键词搜索、分类与状态筛选。
- 新建与编辑 Markdown 文档；发布、草稿、归档状态。
- 数据持久化；更新版本号；两个页面同时编辑时检查冲突。
- 十篇模拟文档自动导入，服务重启不重复导入、不覆盖手动修改。
- 页面内「本周学习」、中文学习指南和接口说明。
- 后端行为测试、前端 TypeScript 检查与构建配置。

当前搜索是关键词匹配，不是 AI；尚未加入模型、向量库、自动工单和身份认证。无需 API 密钥。所有示例中的平台、制度、编号和时长均为模拟内容。

## 开始使用

### 安装后启动

完成下方依赖安装后，在项目目录运行：

```bash
./scripts/dev.sh
```

也可以在 Finder 中双击 `启动项目.command`。保持打开的终端窗口；结束时按 Control+C。

- 页面：http://127.0.0.1:5173
- 后端接口说明：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/api/health

脚本仅监听本机，遇到端口被其他程序占用会退出，不会结束其他程序。

### 首次安装

需要 Python 3.11+、Node.js 22.12+（建议 Node.js 24）和 pnpm 11。首次安装需要网络；本机脚本也会尝试使用 Codex 随附的运行环境。

```bash
./scripts/setup.sh
./scripts/dev.sh
```

如已使用其他 Python，可通过 `KB_PYTHON=/绝对路径/python3 ./scripts/setup.sh` 指定。项目依赖安装在 backend/.venv 和 frontend/node_modules，不修改系统 Python。

### 分别启动，便于学习

终端 A，在 backend 目录运行：

```bash
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

终端 B，在 frontend 目录运行：

```bash
pnpm dev
```

前端把 `/api` 请求转发给 8000 端口；浏览器始终请求同一页面地址。前端修改实时刷新；使用一键脚本时，后端代码修改后需停止并重新启动服务。学习时也可自己给 uvicorn 增加 `--reload`。

## 验证

在项目目录：

```bash
./scripts/check.sh
```

它运行后端行为测试、TypeScript 检查与前端构建。测试使用临时数据库，不改页面数据。

手动验收：

1. 打开页面，初始应有 10 篇文档、4 个分类。
2. 搜索 `ACCESS_DENIED`，查看权限排查文档；清空搜索，再试分类与状态筛选。
3. 新建一篇文档，刷新页面后仍应存在。
4. 编辑文档后版本从 v1 变成 v2；将它改为草稿或归档，再使用状态筛选找到它。
5. 两个页面同时打开同一文档的编辑器，先保存一页，另一页保存时应显示冲突且保留输入。
6. 停止后端，点击「重新连接」观察错误状态；恢复服务后重试。
7. 在手机宽度下查看文档、打开新建表单，确认内容可用。

## 目录

```text
backend/
  app/main.py       接口、状态码和生命周期
  app/models.py     输入输出的数据规则
  app/store.py      SQLite 读写与种子导入
  tests/test_api.py 行为测试
  requirements.txt 已验证的 Python 依赖版本
frontend/
  src/api.ts        数据类型和请求入口
  src/App.tsx       列表、详情、编辑器与学习页
  src/styles.css    响应式样式
  pnpm-lock.yaml    已验证的前端依赖版本
knowledge/
  manifest.json    十篇资料的编号、分类和标签
  *.md             模拟文档正文
docs/
  第一周学习指南.md
  接口与数据说明.md
  下一周验收题.json
scripts/
  setup.sh         安装项目依赖
  dev.sh           启动两个本地服务
  check.sh         运行检查
```

## 文档管理说明

数据库默认在 `backend/data/knowledge.db`。页面新建和编辑修改的是数据库，不会反写 Markdown。原始 Markdown 是种子和下一阶段导入功能的输入。当前采用只导入缺失编号的方式，避免重启覆盖已修改内容。

备份时先停止服务，再复制数据库文件。不要直接删除正在运行的数据库。开发测试可通过 `KB_DB_PATH` 指向一个新数据库。

## 本周怎么学

先看 [第一周学习指南](docs/第一周学习指南.md)，每次约两小时。建议从 `api.ts` 和浏览器网络面板开始，再读 `main.py`、`models.py`、`store.py`，最后自己增加一篇知识文档。

官方资料：[React](https://react.dev/learn)、[Vite](https://vite.dev/guide/)、[FastAPI 请求体](https://fastapi.tiangolo.com/tutorial/body/)、[Python SQLite](https://docs.python.org/3/library/sqlite3.html)。

## 下一步

第二周先加入文档分段、向量生成、检索结果查看。届时把 Store 边界迁移为 PostgreSQL/pgvector，并保留当前接口的数据结构和版本语义。先验证能找到正确依据，再接回答生成。

当前可在简历中如实表述为「研发知识库项目开发中，已完成文档管理前后端与本地持久化」。完成 AI 检索、评测和部署后，再增加对应的项目成果。
