# Render 免费版部署说明

## 1. 准备账号

注册或登录 Render：

```text
https://render.com
```

Render 通常从 GitHub 仓库部署，所以建议先把本项目上传到一个 GitHub 私有仓库。

## 2. 部署方式

本项目已经包含 Render 需要的文件：

- `render.yaml`
- `Procfile`
- `requirements.txt`
- `local_dashboard.py`

在 Render 新建 Web Service 时选择这个项目仓库即可。

如果 Render 没有自动识别配置，可以手动填写：

```text
Environment: Python
Build Command: pip install -r requirements.txt
Start Command: python local_dashboard.py
Plan: Free
```

## 3. 设置登录密码

在 Render 的 Environment Variables 里添加：

```text
DASHBOARD_PASSWORD=你自己的登录密码
```

建议再添加一个随机密钥：

```text
DASHBOARD_SECRET=一串很长的随机字符
```

如果使用 `render.yaml` 蓝图部署，`DASHBOARD_SECRET` 会自动生成，但 `DASHBOARD_PASSWORD` 需要你手动填写。

## 4. 打开网址

部署成功后，Render 会给你一个网址，例如：

```text
https://us-strategy-dashboard.onrender.com
```

打开后会先进入登录页，输入 `DASHBOARD_PASSWORD` 后才能进入看板。

## 5. 免费版限制

- 15 分钟没人访问会自动休眠。
- 冷启动可能需要几十秒到约 1 分钟。
- 免费服务的本地文件不是永久存储，重启后 `output/latest_result.json` 可能回到仓库里的版本。
- Yahoo Finance 下载速度和稳定性取决于 Render 免费实例网络环境。

这套部署适合个人测试和随时查看，不建议直接作为实盘交易系统。
