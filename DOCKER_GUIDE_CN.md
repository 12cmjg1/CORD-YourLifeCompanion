# Docker 入门指南

这份文档帮助没有基础的同学，用最少的概念理解本项目的 Docker 运行方式，并能独立完成“启动、停止、查看日志、清理数据”等操作。

## 一句话理解 Docker
Docker 就像一个“标准化运行盒子”，把程序和它的运行环境一起打包，保证你在本地和服务器上看到的是同样的结果。

## 这套记忆系统里有什么
本项目用 Docker 同时启动三样东西：
- `memory-service`：记忆写入、检索、画像更新
- `chat-service`：对话入口
- `ollama`：本地模型服务（Qwen + 向量模型）

它们的协作关系：
1. `memory-service` 调用 `ollama` 做摘要与向量
2. `chat-service` 调用 `memory-service` 获取记忆
3. 前端调用 `chat-service` 返回答案

## 必备条件
1. 安装 Docker Desktop（Windows）
2. 确保 `docker` 和 `docker compose` 命令可用

检查是否安装成功：
```bash
docker -v
docker compose version
```

## 最小启动步骤（只需 3 步）
1. 在项目根目录创建 `.env.dev`
   - 复制 `.env.dev.example` 为 `.env.dev`
2. 启动所有服务
```bash
docker compose -p memory-system up --build
```
3. 拉取模型（在新终端执行）
```bash
docker exec -it memory-system-ollama-1 ollama pull qwen2.5:7b-instruct
docker exec -it memory-system-ollama-1 ollama pull nomic-embed-text
```
如果容器名不一样，先 `docker ps` 看名字。

## 常用命令速查
### 启动
```bash
docker compose -p memory-system up --build
```

### 后台运行
```bash
docker compose -p memory-system up -d
```

### 停止
```bash
docker compose -p memory-system down
```

### 查看运行中容器
```bash
docker ps
```

### 查看日志
```bash
docker compose -p memory-system logs -f
```

## 端口是什么意思（最容易混淆）
在 `docker-compose.yml` 里配置了端口映射：
- `8001` → `memory-service`
- `8002` → `chat-service`
- `11434` → `ollama`

你在浏览器或 Postman 里访问的是“本机端口”，Docker 会把请求转发到容器里。

## 数据会保存在哪里
项目根目录下的：
```
data/memory
data/ollama
```
说明：
- `data/memory`：SQLite + 向量库
- `data/ollama`：模型缓存

这两个目录删除后，系统会重新生成空数据（模型需要重新 pull）。

## 什么时候需要重新 build
如果你改了 Python 代码或依赖，需要重新 build：
```bash
docker compose -p memory-system up --build
```
如果只是正常启动，不改代码：
```bash
docker compose -p memory-system up -d
```

## 常见问题（快速排查）
### 1) `project name must not be empty`
用固定项目名启动：
```bash
docker compose -p memory-system up --build
```

### 2) `env file .env.dev not found`
确保已复制 `.env.dev.example` → `.env.dev`

### 3) `pull python:3.11-slim` 失败
先手动拉镜像：
```bash
docker pull python:3.11-slim
```
或配置 Docker 镜像加速。

### 4) 前端请求失败
检查 `chat-service` 和 `memory-service` 是否还在运行：
```bash
docker ps
```

## 一句话总结
你只需要记住：
1. `docker compose -p memory-system up --build` 启动
2. `.env.dev` 必须存在
3. `ollama pull` 要做一次

完成后，系统就能正常运行。
