# JX 自动交易机器人

Windows 桌面版 3.4.0，支持本地模拟、币安测试网和独立交易账户。默认不启动交易，实盘需再次确认。

## 使用

先核对交易所仓位与保护单，再退出旧程序。从 [正式版本](https://github.com/jinxiaoweb3/JX-/releases/latest) 下载 JX-Windows.zip。解压到新的可写目录，保留 _internal 文件夹，双击 Start.bat。源码运行需要带 Tk 的 Python 3.10 或以上版本。详见使用说明.txt。

## 更新

固定更新源为 https://github.com/jinxiaoweb3/JX-/releases 。启动后检查正式版本，也可点击「检查更新」。没有发布时不会下载安装。客户端只接受符合签名和版本规则的 JX-Windows.zip。详见使用说明.txt。

## 发布者

仓库为公开仓库，提交前请逐项检查文件。绝不提交 API 凭据、交易历史、个人配置、日志或本地构建目录。
发布流程位于 .github/workflows/jx-release.yml。首次 3.4.0 使用所有者专用的初始化提交，后续仅限所有者推送版本标签并执行发布任务，不会因本地解压或运行而发布。
先检查测试和策略，更新 updater.py 的 VERSION 以及 CHANGELOG.md，确保版本号与要发布的 v主版本.次版本.修订号 标签完全一致。工作流在 Windows 上测试、构建、生成 GitHub 签名构建证明并发布。发布前先检查 Actions 权限与仓库保护规则。请检查 GitHub Actions 运行结果。
