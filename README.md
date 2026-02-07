# 记忆系统（Python + Docker）

这是一个面向“长期用户画像 + 可检索记忆”的后端系统：外部 API 提供的纯文本会被整理为用户画像、语义事实与事件记忆，落库后再通过检索增强生成（RAG）为 AI 对话提供上下文。前端仅通过 API 调用，不会被系统主动推送内容。

**整体架构（简述）**
系统由 3 个核心服务协同完成：
- `memory-service`：负责写入、检索、画像更新、摘要归档、数据库与向量索引
- `chat-service`：负责对话入口、拼装上下文、调用模型生成回答
- `ollama`：本地模型服务（聊天与向量）

**核心特色**
- 外部文本自动写入：`/memory/ingest` 接收任意文本并抽取画像与事实
- RAG 检索增强：向量检索相关记忆 + 画像 + 周摘要共同参与生成
- 周期性摘要归档：按周总结 episodic + semantic 记忆，减少噪声，提高召回质量
- 多模型可切换：Ollama / DeepSeek / OpenAI / 通义千问，前后端均可切换
- 回答风格可控：可在请求里指定风格，默认简洁直接
- 调试模式：可返回记忆片段与摘要，便于排查
- 用户级清理：支持删除指定用户的全部记忆与索引

**你提出的修改建议（已落地）**
- 每周总结旧对话为摘要，并在每次对话前回顾
- 对话可选择调试模式与普通模式
- 回答风格可自定义，默认不冗长
- 支持多模型选择与切换（前端按钮 + 环境变量）
- 摘要处理默认使用 Ollama（可切换）
- 支持筛选并删除指定用户的全部数据
- 前端界面优化为暖色调控制台布局

**技术栈**
- 后端：Python、FastAPI、Pydantic
- 数据库：SQLite（结构化记忆与画像）
- 向量库：Chroma（语义检索）
- 模型：Ollama（本地）+ DeepSeek / OpenAI / 通义千问（可切换）
- 前端：Vue 3（CDN 单页）
- 部署：Docker + Docker Compose

**目录结构（重点文件）**
- `docker-compose.yml`：编排 `memory-service` / `chat-service` / `ollama`
- `.env.dev.example` / `.env.prod.example`：环境变量模板
- `memory_service/app/main.py`：记忆服务入口与路由
- `memory_service/app/memory.py`：核心写入、检索、摘要、归档逻辑
- `memory_service/app/db.py`：SQLite 表结构与 CRUD
- `memory_service/app/llm.py`：Ollama 与 OpenAI 兼容接口封装
- `chat_service/app/main.py`：对话入口、模型选择、上下文拼装
- `chat_service/app/llm.py`：对话模型调用封装
- `frontend/index.html`：前端控制台（模型切换按钮在这里）
- `data/`：SQLite 与 Chroma 数据落盘目录

**功能与数据流（从写入到回答）**
1. 外部 API 文本 -> `POST /memory/ingest`
2. `memory-service` 提取画像、语义事实、事件记忆并落库
3. 文本切分 -> 向量化 -> 存入 Chroma
4. 用户提问 -> `POST /chat`
5. `chat-service` 获取画像 + 相关记忆 + 周摘要
6. 组装提示词并调用模型生成回答

**RAG 是否使用**
是。系统通过 Chroma 进行向量检索，将检索到的记忆片段、画像与摘要拼装后交给模型生成回答，这就是典型的 RAG 流程。

**环境变量说明（关键项）**
- `CHAT_PROVIDER`：对话模型来源，可选 `ollama` / `deepseek` / `openai` / `qwen`
- `SUMMARY_PROVIDER`：摘要模型来源，默认 `ollama`
- `OLLAMA_CHAT_MODEL` / `OLLAMA_EMBED_MODEL`：本地模型名称
- `DEEPSEEK_*` / `OPENAI_*` / `QWEN_*`：云模型配置
- `MEMORY_DB_PATH` / `CHROMA_PATH`：数据存储路径

**本地启动**
1. 复制环境变量模板并填写

```bash
copy .env.dev.example .env.dev
```

2. 启动服务

```bash
docker compose -p memory-system up --build -d
```

3. 拉取本地模型（Ollama）

```bash
docker exec -it memory-system-ollama-1 ollama pull qwen2.5:7b-instruct
docker exec -it memory-system-ollama-1 ollama pull nomic-embed-text
```

4. 打开前端页面
- 直接打开 `frontend/index.html`
- 或用任意静态服务器托管该目录

**远程部署（Linux 服务器）**
目标：远端环境与本地一致，避免“本地能跑、远端崩”。

1. 安装 Docker 与 Docker Compose

```bash
curl -fsSL https://get.docker.com | sh
sudo apt-get install -y docker-compose
```

2. 上传项目代码

```bash
scp -r . user@your-server:/opt/memory-system
```

3. 配置生产环境变量

```bash
cd /opt/memory-system
cp .env.prod.example .env.prod
```

4. 填写 `.env.prod`
- 配置 API Key（DeepSeek / OpenAI / 通义千问）
- 选择默认模型 `CHAT_PROVIDER`
- 选择摘要模型 `SUMMARY_PROVIDER`

5. 启动服务

```bash
docker compose -p memory-system --env-file .env.prod up --build -d
```

6. 拉取 Ollama 模型（如用本地推理）

```bash
docker exec -it memory-system-ollama-1 ollama pull qwen2.5:7b-instruct
docker exec -it memory-system-ollama-1 ollama pull nomic-embed-text
```

7. 放行端口或配置反向代理
- 默认端口：`8001`（memory-service）、`8002`（chat-service）、`11434`（ollama）
- 可用 Nginx 反向代理到公网域名

**前端接入（给前端设计者）**
前端只需要调用 API，不需要知道底层实现细节。

可用接口：
- `POST /memory/ingest`：写入外部文本
- `POST /memory/search`：检索记忆片段
- `GET /memory/profile`：读取用户画像
- `POST /memory/update`：更新用户画像
- `POST /memory/delete_user`：删除指定用户全部记忆
- `POST /chat`：对话（支持 `debug` 与 `style`）

示例请求（聊天）：

```json
{
  "user_id": "u1",
  "question": "我该怎么安排今天的学习？",
  "provider": "ollama",
  "style": "简洁直接",
  "debug": false
}
```

**数据库与存储说明**
- SQLite 负责：画像、语义事实、事件记忆、周摘要、归档表
- Chroma 负责：向量索引与语义检索
- 周摘要产生后会将旧的 episodic + semantic 归档，以降低存储与检索噪声

**常见问题**
- 可以切换模型吗：可以，`.env` 或前端模型按钮都支持切换
- 摘要默认用什么：默认 `SUMMARY_PROVIDER=ollama`
- 是否可替换数据库：可以，SQLite 可升级为 PostgreSQL + pgvector

**参考**
- `Sessions and memory.js`：记忆体系与设计思路参考文档
