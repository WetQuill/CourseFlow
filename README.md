# 课序 CourseFlow

课序 CourseFlow 是一个面向大学生课程学习的 AI 资料整理与复习平台。第一阶段完成项目基础骨架、课程管理、资料上传和基于文件名的课程自动识别；智能归档可选接入大模型做文件名兜底识别，暂不接入 OCR、文档解析、向量检索或复习计划生成。

## 技术栈

- 后端：Python FastAPI、SQLAlchemy 2.0
- 数据库：PostgreSQL
- 后续向量检索：pgvector
- 前端：Next.js、React、TypeScript
- 文件存储：本地 `uploads/` 文件夹
- 文件预览：PDF.js、React Markdown；PPT/PPTX 通过 LibreOffice 转为缓存 PDF
- 配置：`.env` 环境变量，真实 API Key 不进入仓库

## 项目结构

```text
CourseFlow/
├── backend/
│   ├── app/
│   │   ├── api/          # 课程与资料上传接口
│   │   ├── core/         # 环境变量与应用配置
│   │   ├── db/           # SQLAlchemy 连接和 Base
│   │   ├── models/       # User、Course、Material 数据模型
│   │   ├── schemas/      # API 请求和响应结构
│   │   ├── services/     # 课程词库、自动识别等业务服务
│   │   └── main.py       # FastAPI 应用入口
│   └── requirements.txt
├── frontend/
│   ├── app/
│   ├── components/
│   ├── lib/
│   └── package.json
├── uploads/              # 本地上传文件目录，运行时自动创建
├── .env.example
├── .gitignore
├── Plan.md
└── README.md
```

## 环境变量

复制示例文件并按本地环境修改：

```bash
cp .env.example .env
```

关键配置：

```env
DATABASE_URL=postgresql+psycopg://postgres:password@localhost:5432/courseflow
UPLOAD_DIR=./uploads
MAX_UPLOAD_SIZE_MB=50
LIBREOFFICE_BINARY=soffice
DOCUMENT_PREVIEW_TIMEOUT_SECONDS=60
LLM_PROVIDER=openai
LLM_API_KEY=your_api_key_here
LLM_BASE_URL=
LLM_MODEL=gpt-4o-mini
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

`LLM_MODEL` 指定大模型课程识别使用的模型名称，默认为 `gpt-4o-mini`；使用兼容 OpenAI API 的其他服务时，需同步设置 `LLM_BASE_URL` 和对应的 `LLM_MODEL`。DeepSeek 配置会根据 `LLM_PROVIDER=deepseek`、`deepseek-*` 模型名或 `api.deepseek.com` Base URL 自动使用 `/chat/completions` 和 JSON Output；OpenAI 配置继续使用 Responses API 结构化输出。`LLM_API_KEY` 为空或仍是 `your_api_key_here` 时，后端会跳过大模型识别，只使用本地课程词库。请不要把真实 Key 写入 `.env.example` 或提交到仓库。

## 数据库配置

本项目第一阶段使用 PostgreSQL，并在 FastAPI 启动时通过 SQLAlchemy `create_all` 自动创建基础表。

示例：

```bash
createdb courseflow
```

如果本地 PostgreSQL 用户名、密码或端口不同，请修改 `.env` 中的 `DATABASE_URL`。

## 启动后端

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

后端默认地址：

```text
http://localhost:8000
```

常用入口：

- 健康检查：`GET http://localhost:8000/health`
- Swagger 文档：`http://localhost:8000/docs`
- 创建课程：`POST /api/courses`
- 课程列表：`GET /api/courses`
- 上传资料：`POST /api/courses/{course_id}/materials`
- 智能上传资料：`POST /api/courses/auto-materials`

智能上传会先从文件名中识别课程名，例如：

```text
自动控制原理_第1章_课件.pdf
模电_期末复习.docx
数据结构-作业3.md
```

如果识别到的课程还不存在，后端会自动创建课程并把资料保存到对应目录。智能上传会先使用内置常见本科课程词库和常用简称做确定性匹配；匹配失败且已配置 `LLM_API_KEY` 时，再把文件名、已有课程名和内置课程名发送给大模型兜底判断。大模型只能返回候选课程名或 `cannot judge`，后端会再次校验课程名，避免凭空创建课程。

当前版本不读取文件正文；文件名和大模型都无法判断课程时，接口会返回提示，让用户改用“指定课程”上传。

可以使用诊断脚本按当前 `.env` 配置发起一次真实的大模型课程识别请求。默认测试文件名为 `07_参数估计`，也可以传入其他文件名：

```bash
backend/.venv/bin/python backend/scripts/check_course_llm.py
backend/.venv/bin/python backend/scripts/check_course_llm.py "自动控制第3章"
```

脚本不会输出 API Key。返回码为 `0` 表示模型返回了合法候选课程；返回码为 `1` 表示 LLM 未启用、请求或响应异常、模型返回 `cannot judge`，或返回了候选列表外的课程。接口异常和 JSON 解析错误会同时显示在 INFO 日志中。该脚本会调用真实模型服务，可能产生少量 API 费用。

## 启动前端

```bash
cd frontend
npm install
npm run dev
```

前端默认地址：

```text
http://localhost:3000
```

PDF 和 Markdown 文件可直接在档案阅读器中打开。PPT/PPTX 会在首次预览时调用 LibreOffice
生成 PDF 缓存，因此运行后端的机器需要安装 LibreOffice，并确保 `LIBREOFFICE_BINARY`
指向 `soffice` 可执行文件。macOS Homebrew 可使用 `brew install --cask libreoffice`；服务器部署时
建议将转换任务放在受限容器或独立 worker 中。

如果后端地址不是 `http://localhost:8000`，请在前端运行环境中设置：

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

## 上传路径配置

`UPLOAD_DIR` 支持绝对路径或相对路径。相对路径会以项目根目录为基准解析，例如：

```env
UPLOAD_DIR=./uploads
```

上传到课程 `1` 的文件会保存到：

```text
uploads/course_1/
```

数据库 `materials` 表会保存原始文件名、安全化后的存储文件名、MIME 类型、文件大小、存储路径和资料类型。

## 内置课程词库

`backend/app/services/course_catalog.py` 内置了第一版常见课程名称与简称，包括通识课、数学物理基础课、计算机、电气电子、自动化、机械、土木、经管、法学、文学、医学、生物、建筑与设计等方向，例如 `自动控制原理`、`模拟电子技术`、`数字电子技术`、`数据结构`、`操作系统`、`高等数学`、`线性代数`。

这不是全国高校课程的官方全集，而是面向第一阶段自动归档的基础词库。后续可扩展为：

- 从学校培养方案导入课程清单。
- 为每个用户维护个人课程别名。
- 结合 OCR、文档解析和大模型识别资料内容。
- 将课程识别结果写入可人工确认的审核队列。

## 后续开发计划

1. 用户注册、登录和课程所有权控制。
2. 引入 Alembic 管理数据库迁移。
3. 从学校培养方案或教务系统导入课程词库。
4. 增加 PDF、PPT、Word、图片 OCR 和课堂笔记文本解析。
5. 接入 pgvector，保存切分后的文本块向量。
6. 扩展大模型能力，生成知识点、课程知识树、考点总结和课程问答。
7. 增加自测题生成、错题归纳和复习计划。
8. 增加异步任务队列和上传处理进度。

## 第一阶段状态

当前阶段提供基础可运行骨架：创建课程、查看课程列表、上传课程资料、根据文件名自动识别课程并保存文件元数据；配置 `LLM_API_KEY` 后可启用文件名大模型兜底识别。
