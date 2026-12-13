# 知序 · KnowFlow

让经验成为下一次的答案。面向研发支持场景的知识管理与 AI 应用学习项目。

React + TypeScript · FastAPI · PostgreSQL / pgvector · 本地中文 Embedding · Markdown

![KnowFlow 知识空间界面](docs/images/overview.png)

## 为什么做这个项目

研发支持中的重复提问，往往与资料分散、操作说明不完整和知识更新滞后有关。KnowFlow 从可维护的文档管理开始，逐步建设“知识检索—有据问答—未解决反馈—知识改进”的闭环。

这是一个借助 AI 辅助开发的个人学习项目。仓库记录实际实现、验证和后续迭代；当前版本不代表已经完成企业级 AI 交付，也不使用任何前公司的内部资料。

## 当前进度

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| Week 1 | 文档管理前后端、版本检查、10 篇模拟资料 | 已完成并本地验证 |
| Week 2 | 文档分段、向量检索、检索结果检查 | 已完成并本地验证 |
| Week 3 | 带来源引用的问答与证据不足处理 | 计划中 |
| Week 4 | 问题澄清、模拟工单工具调用 | 计划中 |
| Week 5–7 | 反馈闭环、评测、权限与交付说明 | 计划中 |

[第二周学习指南](docs/第二周学习指南.md) · [检索评测结果](docs/检索评测结果.json) · [本地验证记录](docs/验证记录.md) · [第一周学习指南](docs/第一周学习指南.md) · [接口说明](docs/接口与数据说明.md) · [迭代记录](CHANGELOG.md)

第二周版本：文档管理、本地中文向量模型、PostgreSQL/pgvector 检索，以及 10 篇自编模拟研发知识。可核对命中片段、来源、版本与原文位置。尚未生成回答。

## 已完成

- 文档列表、正文阅读、关键词搜索、分类与状态筛选。
- 新建与编辑 Markdown 文档；发布、草稿、归档状态。
- 数据持久化；更新版本号；两个页面同时编辑时检查冲突。
- 十篇模拟文档自动导入，服务重启不重复导入、不覆盖手动修改。
- 页面内「本周学习」、中文学习指南和接口说明。
- 后端行为测试、前端 TypeScript 检查与构建配置。

文档列表保留关键词搜索；「检索验证」支持自然语言向量检索、分类筛选和 Top-K 片段查看。索引只检索当前版本的已发布文档，失败重建保留上次成功索引。尚未生成回答、自动工单和身份认证。无需 API 密钥。所有示例中的平台、制度、编号和时长均为模拟内容。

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

需要 Python 3.12+、Node.js 22.12+（建议 Node.js 24）和 pnpm 11。首次安装需要网络；本机脚本也会尝试使用 Codex 随附的运行环境。

```bash
./scripts/setup.sh  # 包含下载本地中文模型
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

它运行后端行为测试、TypeScript 检查与前端构建。测试使用临时数据库，不改页面数据；未设置 TEST_DATABASE_URL 时跳过真实 PostgreSQL 集成测试，GitHub CI 使用 pgvector PostgreSQL 服务执行该测试。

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
  app/store.py      共享文档操作与 SQLite 测试存储
  app/database.py   PostgreSQL 与旧数据迁移
  app/chunking.py   带原文位置的 Markdown 分段
  app/embedding.py  本地中文模型
  app/retrieval.py  索引构建、版本过滤与向量检索
  tests/test_api.py 行为测试
  requirements.txt 已验证的 Python 依赖版本
frontend/
  src/api.ts        数据类型和请求入口
  src/App.tsx       列表、详情、编辑器与学习页
  src/Retrieval.tsx 检索验证、索引状态与来源展示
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

默认数据在 `backend/data/postgres`，由 pgembed 管理本机 PostgreSQL；也可通过 `DATABASE_URL` 使用已安装 pgvector 的外部数据库。Python 3.12+，本地模式建议 macOS 15+ 或 Linux；其他平台请确认 pgembed/ONNX Runtime 对应 wheel 支持，或连接外部 PostgreSQL。

第一周 SQLite 的内容会在 PostgreSQL 文档表为空时一次性迁移，保留旧文件及其备份。迁移后的修改只保存在 PostgreSQL。备份请停止服务后复制整个 PostgreSQL 数据目录，或使用 pg_dump；数据库、模型缓存和 API 密钥不提交仓库。

原始 Markdown 是种子资料，页面编辑不会反写文件；重启只补入缺失编号，不覆盖已有修改。单元测试使用临时 SQLite，集成测试通过 TEST_DATABASE_URL 使用隔离的 PostgreSQL schema。

## 本周怎么学

第二周请看 [第二周学习指南](docs/第二周学习指南.md)，每次约两小时。先在检索页提问，再沿 `Retrieval.tsx → main.py → retrieval.py → embedding.py` 阅读请求链。第一周基础保留在 [第一周学习指南](docs/第一周学习指南.md)。

官方资料：[React](https://react.dev/learn)、[Vite](https://vite.dev/guide/)、[FastAPI 请求体](https://fastapi.tiangolo.com/tutorial/body/)、[Python SQLite](https://docs.python.org/3/library/sqlite3.html)。

## 第二周验证与下一步

打开「检索验证」，点击「建立索引」，输入“测试环境默认保留几天？”，核对候选片段与原文。新增或编辑后点击「更新索引」；旧版本与草稿、归档文档立即排除。模型缓存缺失时先运行 `./scripts/prepare-model.sh`。

```bash
backend/.venv/bin/python scripts/evaluate.py
```

当前公开开发题中，12 道检索题 Top-1 文档命中 10/12，Top-5 文档命中 11/12。分数不是回答正确率，也不是独立测试集效果。未知问题仍可能返回无关近邻；详见 [评测结果](docs/检索评测结果.json)。

下一步接入带引用的回答生成、证据不足处理和问题澄清。可如实写为「已完成知识管理、本地中文向量检索与来源核对；使用 PostgreSQL/pgvector，并记录检索评测与失败样本」。
