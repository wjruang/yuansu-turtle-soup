# 元素知识海龟汤

GitHub 仓库：https://github.com/wjruang/yuansu-turtle-soup

一个「化学元素知识 × 海龟汤推理」的互动学习小站：读一段神秘的「汤面」，通过提问、提示和猜题找出隐藏的化学元素，答对后解锁结构化的元素知识卡。

- 前端：原生 HTML / CSS / JS（无框架、无构建步骤）
- 后端：Python 3.11+ / FastAPI / Uvicorn
- 数据：SQLite 单文件（默认 `data/app.db`），无需额外数据库
- 管理：网页后台（题目与知识卡编辑、批量上传、AI 提示词、导出、版本记录）

![首页](docs/screenshots/home.png)

| 题目页 | 元素知识卡 | 管理后台 |
| --- | --- | --- |
| ![题目页](docs/screenshots/play.png) | ![元素知识卡](docs/screenshots/element.png) | ![管理后台](docs/screenshots/admin.png) |

> 画面中的 3 道题与 4 张知识卡（H、C、O、Na）是内置演示数据，可在后台修改或删除。另有 6 张竞赛拓展知识卡（Cr、Mo、W、Fe、Ru、Os）与 4 道竞赛题，由 `scripts/seed_competition.py` 导入，内容整理自格林伍德《元素化学》下册（铬族、铁族）与化学竞赛元素化学笔记。

## 功能一览

**玩家端**

- 题库列表：关键词、难度、标签筛选，随机一题
- 题目页：汤面、预设追问（是 / 否 / 无关于 / 是也不是）、分档提示（解锁扣分）、猜元素（支持中文名、元素符号、原子序数）、放弃揭晓
- 计分：基础分 100 − 已解锁提示扣分 − 错误猜测次数 × 5，答对锁定、放弃归零；参数可按题配置
- 元素知识库：按名称 / 符号 / 原子序数 / 别名搜索，按周期、族、类别筛选；卡片包含物理性质、化学性质、典型反应、化合物、存在形式、用途、易错点、记忆技巧等
- 我的进度：匿名保存在浏览器 `localStorage` 的玩家 ID 下（换浏览器或清缓存会丢失）
- 答对后展示汤底与知识卡入口；支持深色模式与移动端

**管理后台**（`/admin`）

- 管理员令牌登录（HttpOnly Cookie 会话，默认 8 小时）
- 题目：列表、搜索、编辑（PATCH）、新建、上架/下架、软删除、导出 JSON、版本记录
- 元素知识卡：列表、编辑、上下架、删除、导出 JSON、覆盖率统计
- 批量上传：粘贴 JSON 先「校验预览」（`dryRun`），再确认导入；支持部分成功（207）返回逐条错误
- AI 提示词：按当前站点地址生成「题目生成提示词」和「元素知识卡生成提示词」（内含上传令牌与字段说明，可直接粘贴给任意大模型）
- 令牌管理：查看 / 复制三类令牌与上传接口说明

**数据与接口**

- 题目、知识卡按 ID / 元素唯一键 upsert，内容未变化不产生新版本，保留最近 20 个版本
- 玩家端接口只下发白名单字段，未答对前不返回答案、解析、未解锁提示
- 版本更新通过 SSE（`/api/events`）通知页面，断线自动降级为 20 秒轮询
- 项目骨架、数据模型、接口与验收清单见 `docs/元素知识海龟汤-项目框架.md`

## 目录结构

```
app/                  FastAPI 后端
  main.py             全部接口与页面路由
  models.py           Pydantic 校验模型（题目 / 知识卡 / 批量请求）
  db.py               SQLite 初始化与连接
  auth.py             令牌与会话
  prompts.py          给 AI 用的上传提示词
  refdata.py          118 种元素基准数据
web/                  前端静态页面
  index.html play.html elements.html element.html me.html admin.html
  assets/css/style.css
  assets/js/*.js
scripts/
  seed_demo.py        导入演示数据（4 张知识卡 + 3 道题）
  seed_competition.py 导入竞赛拓展数据（Cr/Mo/W/Fe/Ru/Os 6 张知识卡 + 4 道竞赛题）
  smoke_test.py       冒烟测试（覆盖上传、脱敏、提问、猜题、管理）
docs/
  元素知识海龟汤-项目框架.md
  screenshots/        页面截图
Dockerfile / docker-entrypoint.sh / render.yaml   部署文件
start.ps1             本地一键启动
```

## 本地运行

需要 Python 3.11 或更高版本。

```powershell
# 1. 进入项目目录
cd D:\元素

# 2. 安装依赖（只需第一次）
python -m pip install -r requirements.txt

# 3. 启动（也可以直接运行 .\start.ps1）
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 http://127.0.0.1:8000 。

- 首次启动如果没有 `.env`，会自动生成随机令牌并打印在启动日志里；当前目录已有一份本地 `.env`，管理员令牌见其中的 `ADMIN_TOKEN`。**`.env` 包含密钥，不要上传到 GitHub。**
- 想改令牌：编辑 `.env` 中的 `ADMIN_TOKEN` / `QUESTION_UPLOAD_TOKEN` / `ELEMENT_UPLOAD_TOKEN`（或删除它们让服务重新生成），然后重启。
- 管理后台：http://127.0.0.1:8000/admin ，输入 `ADMIN_TOKEN` 登录。
- 演示数据与竞赛拓展数据已导入到 `data/app.db`；需要重新导入时，在服务运行时执行：

```powershell
python scripts/seed_demo.py
python scripts/seed_competition.py
```

  > 注意：这两个脚本按 upsert 覆盖内置卡片/题目；在后台手改过这些卡片后，重新运行脚本会恢复为脚本内的内容（自定义的新卡片不受影响）。

- 冒烟测试（在服务运行时执行，会写入并清理 `q-test-001` 与 H 知识卡，请勿对生产库运行）：

```powershell
python scripts/smoke_test.py
```

## 环境变量

| 变量 | 说明 | 默认 |
| --- | --- | --- |
| `ADMIN_TOKEN` | 管理员后台登录令牌 | 自动生成并打印 |
| `QUESTION_UPLOAD_TOKEN` | 题目上传令牌（给 AI 提示词用） | 自动生成并打印 |
| `ELEMENT_UPLOAD_TOKEN` | 元素知识卡上传令牌 | 自动生成并打印 |
| `DATA_DIR` | SQLite 数据目录 | `data` |
| `PUBLIC_BASE_URL` | 公网地址，用于生成 AI 提示词中的接口地址 | Render 上取 `RENDER_EXTERNAL_URL`；否则取请求的 Host |
| `ALLOWED_ORIGINS` | 允许跨域的前端来源，逗号分隔 | 空（同源） |
| `COOKIE_SECURE` | 管理员 Cookie 是否仅 HTTPS | `0`（线上请设 `1`） |
| `SESSION_TTL` | 管理员会话有效秒数 | `28800`（8 小时） |
| `SEED_DEMO` | 仅 Docker 入口脚本使用：`1` 时启动后导入演示数据 | `0` |

`.env.example` 是配置模板。

## 关于「GitHub 网站」与部署

先说清一个关键点：**GitHub Pages 只能托管纯静态网页，不能运行 Python 后端和 SQLite。** 本项目的题库、提问、计分、管理后台都需要后端，所以正式上线需要两步：

1. 把代码放到 GitHub 仓库（存档、版本管理，也方便后续更新）；
2. 把仓库连接到支持 Docker 的托管平台（例如 Render），由平台运行后端并给出一个公网网址。

如果你只是想要一个静态展示页，不需要提问/后台，那是另一种做法；需要的话告诉我，可以另外做一个导出静态页的脚本。

### 第 1 步：注册 GitHub 并创建仓库（浏览器即可，不需要安装 Git）

1. 打开 https://github.com/signup 注册并验证邮箱。
2. 点右上角 **+ → New repository**，仓库名例如 `yuansu-turtle-soup`，选 **Public**，不要勾选任何初始化文件，点 **Create repository**。
3. 在仓库页面点 **Add file → Upload files**，把本目录中除以下内容外的所有文件和文件夹拖进去：
   - 不要上传：`.env`、`data/`、`shots/`、`__pycache__/`、`.venv/`（`.gitignore` 已列出）
   - 需要上传：`app/`、`web/`、`scripts/`、`docs/`、`requirements.txt`、`Dockerfile`、`docker-entrypoint.sh`、`render.yaml`、`start.ps1`、`README.md`、`.gitignore`、`.env.example`、`.dockerignore`
   - 网页上传支持把文件夹直接拖进浏览器。隐藏文件（`.gitignore`、`.env.example`、`.dockerignore`）如果拖不进去，用 **Add file → Create new file**，文件名填 `.gitignore` 等，粘贴内容后提交即可。
4. 在下方填写提交说明（如「初始版本」），点 **Commit changes**。

> 本机没有安装 Git，所以上面用网页上传；以后想用命令行管理，可以安装 Git 或 GitHub Desktop，再 `git clone` 仓库。

### 第 2 步：在 Render 上部署后端（免费方案）

Render 支持直接读取仓库里的 `render.yaml`（Blueprint，蓝图部署），也可以手动创建 Web Service：

**方式 A：Blueprint（推荐，一键部署）**

1. 打开 https://render.com 注册并登录（可用 GitHub 账号登录，按提示授权访问 `wjruang/yuansu-turtle-soup` 仓库）。
2. 打开一键部署链接：https://render.com/deploy?repo=https://github.com/wjruang/yuansu-turtle-soup
   （或点 Render 右上角 **+ → Blueprint**，选择 `yuansu-turtle-soup` 仓库。）
3. 确认服务名 `yuansu-turtle-soup`、Runtime 自动识别为 Docker、Instance Type 为 **Free**，点 **Apply / Deploy**。不需要填写任何变量。
   - Render 会自动注入 `RENDER_EXTERNAL_URL`，入口脚本会把它设为 `PUBLIC_BASE_URL`，提示词里的接口地址自动使用公网域名。
4. 等待 2~5 分钟部署完成，页面顶部会显示你的网址（形如 `https://yuansu-turtle-soup.onrender.com`）。
5. 在服务页 **Environment** 里可以看到自动生成的 `ADMIN_TOKEN`、`QUESTION_UPLOAD_TOKEN`、`ELEMENT_UPLOAD_TOKEN`，复制 `ADMIN_TOKEN` 用来登录 `/admin`。
6. 打开你的网址即可访问。首次启动会自动导入演示数据（`SEED_DEMO=1`）。

**方式 B：手动创建**

1. Render 控制台点 **New → Web Service**，连接 GitHub 仓库 `wjruang/yuansu-turtle-soup`。
2. Root Directory 留空；Runtime 选 **Docker**；Instance Type 选 **Free**。
3. 设置环境变量：
   - `DATA_DIR=/data`
   - `COOKIE_SECURE=1`
   - `SEED_DEMO=1`
   - `ADMIN_TOKEN`、`QUESTION_UPLOAD_TOKEN`、`ELEMENT_UPLOAD_TOKEN`（自己生成随机长字符串，或让 Render 生成）
   - `PUBLIC_BASE_URL` 可不填（Render 自动注入 `RENDER_EXTERNAL_URL`，入口脚本会自动使用）
4. Create Web Service，等待构建完成后打开 Render 分配的网址。

部署后的日常更新：改 GitHub 仓库里的文件并提交，Render 会自动重新部署。

**重要：数据持久化。** Render 免费实例的磁盘是临时的，重启/重新部署后 SQLite 数据会回到初始状态（演示数据会重新导入）。如果需要长期保存题目与进度：

- 在 Render 给服务添加一个 Persistent Disk（付费），挂载路径 `/data`，并保持 `DATA_DIR=/data`；
- 或部署到自己的服务器：`docker build -t turtle-soup . && docker run -d -p 8000:8000 -v turtle_data:/data -e SEED_DEMO=1 -e PUBLIC_BASE_URL=https://你的域名 -e COOKIE_SECURE=1 turtle-soup`（前面再套 Nginx/Caddy 做 HTTPS 反向代理）；
- 也可以部署到 Railway、Fly.io 等支持 Docker 的平台，步骤类似。

### 关于 GitHub Pages

如果你还想用 `https://用户名.github.io` 打开页面，只把 `web/` 当静态页发布是**不可行**的：页面里的 `/api/*` 请求需要后端。可以在 GitHub Pages 放一个介绍页/下载页，再链接到 Render 上的正式站点；或者直接使用 Render 分配的网址。按当前需求，建议把 Render 网址当作正式网址。

### 上线后建议

- 管理员令牌和三枚上传令牌只在需要时使用，离开管理后台时点「退出登录」；不要把令牌写进公开仓库。
- 线上务必设 `COOKIE_SECURE=1`（需要 HTTPS，Render 默认提供）。
- 登录后在「提示词」页确认生成的上传接口地址是公网域名（`PUBLIC_BASE_URL` 是否填对）。
- 公开站点如被滥用，可换管理员令牌并重启服务。

## 常见问题

- **页面样式没加载 / 接口 404**：确认直接访问的是站点根地址，且不是用 `file://` 双击打开 HTML（页面请求 `/api` 必须经由后端）。
- **管理员登录后马上掉线**：本地 http 环境请确认 `.env` 里 `COOKIE_SECURE=0`；线上 https 请设为 `1`。
- **修改代码后没变化**：重启服务（后台运行时先结束旧进程）；浏览器强制刷新。
- **端口被占用**：换一个 `--port`，例如 `8000` → `8001`。
- **上传题目/知识卡报 401 或 403**：401 表示没带对应令牌；403 表示令牌类型不对（题目上传要用 `QUESTION_UPLOAD_TOKEN`，知识卡用 `ELEMENT_UPLOAD_TOKEN`，管理员会话也可上传）。
- **Render 部署后数据没了**：免费实例无持久磁盘，见上文「数据持久化」。
- **想调整站点内容**：登录 `/admin`，在「题目」「元素」页直接编辑；也可以用「提示词」页把提示词发给大模型生成 JSON，再在「上传」页校验导入。
