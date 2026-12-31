# AI 待办事项管理器

[![Database tests](https://github.com/bclder/ai-todo-sqlite/actions/workflows/tests.yml/badge.svg)](https://github.com/bclder/ai-todo-sqlite/actions/workflows/tests.yml)

这是一个使用 Python、DeepSeek API 和 SQLite 开发的待办事项管理项目。



用户可以通过自然语言与 AI 对话，由 AI 调用工具完成待办事项的新增、查询、修改、完成和删除。



## 主要功能



- 添加待办事项

- 查询全部待办

- 查询未完成待办

- 修改待办内容和截止日期

- 标记待办为已完成

- 删除待办事项

- 使用 SQLite 保存本地数据

- 使用 AI 工具调用理解用户指令



## 项目结构



- `main.py`：程序入口和 AI 对话流程

- `database.py`：SQLite 数据库操作

- `tool_config.py`：AI 工具定义和调用配置

- `requirements.txt`：项目第三方依赖

- `.gitignore`：不上传到 Git 的本地文件

- `README.md`：项目介绍和使用说明

- `test_database.py`：数据库功能自动化测试

# 本地部署运行

## 安装依赖

```bat

python -m pip install -r requirements.txt

```



## 配置 API Key



在 Windows 命令提示符中设置 DeepSeek API Key：



```bat

set DEEPSEEK_API_KEY=你的API密钥

```



## 运行项目



```bat

python main.py

```

## 运行测试

项目使用 Python 标准库中的 `unittest` 进行数据库自动化测试。

```powershell
python -m unittest -v
```

测试使用临时数据库，不会修改本地的 `todos.db`。

# 项目Docker部署

## 环境准备：

Docker Desktop (参考版本号: 4.103.0;引擎版本: 29.10.2)

WSL (参考版本: 3.0.5.0)

### 如何验证:

终端分别输入 docker version;wsl --version查看版本

注意docker version应当显示Client和Server两个部分

## 构建镜像：

安装git如果本机没有的话：

```powershell
winget install --id Git.Git -e --source winget
```

检查是否已经拥有git:

```powershell
git --version
```

先把项目完整放置于希望构建镜像位置，打开终端切换到该位置目录，示例：

```powershell
git clone https://github.com/bclder/ai-todo-sqlite "$env:USERPROFILE\ai-todo-sqlite"
```

```powershell
cd "$env:USERPROFILE\ai-todo-sqlite"
```

若Git无法正常使用，可用通过GitHub 的 Code → Download ZIP 下载源码、解压并进入包含 Dockerfile 的目录，此时可以跳过前面的git clone和cd,此时cd应切换到解压源码的文件位置

输入

```powershell
docker build -t ai-todo:v3 .
```

## 启动服务：

第一次使用时：打开终端，输入:

```powershell
New-Item -ItemType Directory -Force -Path "$env:USERPROFILE\docker-test"
```
创建示例挂载文件夹

**注意初次部署应当提前创建该文件夹，如已有同名文件夹且内部已有文件应当修改位置；后续启动服务必须继续使用相同的目录，才能读取原有数据，勿对该文件夹内文件随意修改，否则可能导致数据丢失**

**启动示例：**
```powershell
docker run --rm -p 127.0.0.1:8001:8000 -e TODO_DB_PATH=/app/db/todos.db --mount "type=bind,source=$env:USERPROFILE\docker-test,target=/app/db" ai-todo:v3 python -m uvicorn web_api:app --host 0.0.0.0 --port 8000
```

其中
```
127.0.0.1:8001=宿主机 IP 地址:端口;

$env:USERPROFILE\docker-test=挂载位置/数据库位置；
```

端口8001若被占用，可以自行修改，如8002

**注意此时浏览器访问地址也需要改为 [127.0.0.1:8002](http://127.0.0.1:8002)**

可根据需求自行填写，示例仅供参考

### 验证运行结果：如何确认网页、接口及数据持久化正常。

输入[127.0.0.1:8001/health](http://127.0.0.1:8001/health)搜索，网页应当显示{"status":"ok"}

打开网页地址栏输入[127.0.0.1:8001](http://127.0.0.1:8001)搜索，应该正常显示项目对应网页内容

摁f12打开开发者工具，点击network,刷新网页，应该能看到/todos请求，并收到后端返回状态码200

可以任意创建成功一个待办，供之后测试数据持久化使用

## 停止服务：

在终端摁Ctrl+c即可停止服务，示例代码会在关闭后自动删除容器

再次输入之前输入的创建容器指令以重启启动服务，回到原宿主机地址，刷新网页查看待办是否被保留，在开发者工具处检查/todos执行情况

## 如何接入llm以使用完整功能：

终端输入

```powershell
$env:DEEPSEEK_API_KEY = "example_key"
```

其中example_key应该被API Key替换，**注意保护账户隐私财产安全**


随后在同一个 PowerShell 窗口中运行启动命令，并在镜像名称 ai-todo:v3 之前添加 -e DEEPSEEK_API_KEY 参数。

随后能在网页端下方聊天框调用llm，使用ai助手功能

**本模块主要用于启动ai助手功能，非项目底层配置，若不配置API Key，则仅网页版的普通待办功能可以在没有 API Key 的情况下使用。**