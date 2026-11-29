# Ubuntu 新机功能验证（2026-11-29）

结论：重构版在 Ubuntu 24.04 的全新容器内完成 dev 部署，重复部署、真实加解密和断网使用均通过。网络中断曾导致两次安装失败；其中一次暴露了插件部分克隆的问题，已修复下载配置后重新建容器验证。

## 环境与范围

- 复用本机已有的官方 `ubuntu:24.04` 基础镜像，新建两个一次性容器。
- Linux amd64，image ID：`sha256:f299af19e8972fb5363de419b11319b30bfdd93048a567b0e4d933c46bcef8a8`。
- 普通用户 `deployer`，初始 shell 为 Bash，sudo 需要密码；仅为此场景预装 sudo。
- HOME 为空，没有挂载或复制宿主工具、插件缓存、私钥及日常配置。
- 仅在容器内设置中科大 apt 镜像，保留 Ubuntu 签名验证；通过 `--proxy-file` 使用临时 HTTP 代理。
- 首个容器使用 `d9c7d55`。第二个使用同一源码加上 `46660e6` 的修复，已核对容器源码与提交文件的 SHA256 一致。
- 源码通过 Git archive 复制，因此测试运行的是当前分支内容；没有测试远程克隆入口。

安装命令：

```bash
bash install.sh --profile dev --machine-type server \
  --proxy-file /tmp/dotfiles-test-proxy --set-shell
```

## 失败、修复与重跑

1. 首个容器在约 145 秒时以退出码 1 停在 Neovim 插件阶段。`friendly-snippets` 已完成部分克隆，但切换到锁定提交时仍需向 GitHub 获取 blob。TLS 中断后留下了缺失文件，随后被 lazy.nvim 识别为本地修改，无法正常 restore。安装器没有误报成功。
2. 将 lazy.nvim 下载任务并发数限制为 4，并设置 `git.filter = false`。新克隆包含完整对象，避免切换锁定提交时因延迟获取 blob 中断而留下损坏的工作树。代价是首次克隆的数据量增加。配置含义与 [lazy.nvim 文档](https://github.com/folke/lazy.nvim/blob/main/doc/lazy.nvim.txt) 及实际锁定版本源码核对过。
3. 使用修改后的代码另建空容器。首次运行在约 108 秒时遇到 Node 下载的 `tls handshake eof`，正确返回退出码 1，其余 17 个 CLI 已完成安装。
4. 重跑同一命令，复用已完成的 CLI 安装；约 116 秒后完成全部阶段及登录 shell 切换。第二个容器的两次执行共约 224 秒，不能视为一次无故障安装的耗时。
5. 再次执行完整安装，约 13.5 秒成功完成，无需输入 sudo 密码、重装 CLI 或重新克隆插件。

修复针对新的插件克隆；不会自动转换已有部分克隆，也不会强制重置用户修改。首次失败的插件目录未用于后续成功验证，随第一个一次性容器清理。没有添加旧环境迁移或兼容逻辑。

## 功能验证

| 项目 | 实测结果 |
| --- | --- |
| 无交互且无 sudo 凭据 | 提前失败，HOME 下尚未生成配置 |
| sudo 密码输入 | 真实伪终端输入容器专用密码，系统包安装及 shell 切换成功 |
| 系统包与 CLI | dev 的 20 个 apt 包、18 个锁定 CLI 及 doctor 全部通过 |
| 独立命令 | wget、tree，以及 age-keygen、uvx、npm、npx、ya 均可运行 |
| zinit | 管理器及 8 个插件的提交与锁文件一致 |
| zsh 补全 | chezmoi、gh、tldr、uv、uvx 的实际补全注册正确 |
| 代理 | 安装阶段可用；proxy-on/off 行为正确，日常配置未持久化测试代理 |
| Node 项目版本 | `.nvmrc`、`.node-version` 覆盖全局选择，删除后恢复全局版本；没有自动下载项目版本 |
| Neovim 插件 | 35 个插件与锁定提交一致，安装过程未改写插件锁 |
| Mason / Treesitter | 17 个 Mason 工具、29 种实际 parser 安装并验证 |
| age 加解密 | 临时生成测试密钥和密文，真实加密、部署解密成功；身份文件及私密配置权限为 0600 |
| age 失败与关闭 | 无效新密钥失败且保留旧密钥；secrets off 保留已有私密文件但停止加载 |
| 升级与错误处理 | 本地 Git 远端测试验证普通部署保持锁定、显式更新记录新提交；注入 runner 错误时退出码为 1 |
| 编辑器维护 | 普通加载不刷新 Mason 仓库；保留显式 parser 更新回调及 Mason 安装后的 FileType 回调 |
| 干净重构 | 已移除的 `--no-apply`、`--one-shot` 返回未知参数错误 |

安装 ShellCheck 作为额外测试依赖后，执行 `check.sh`：**32 项 Python 测试全部通过，无跳过**；生成清单、Bash/zsh 语法和 ShellCheck 均通过。显式提供了实际安装的 chezmoi、mise、Neovim 及 lazy.nvim 路径，使可选集成测试也参与运行。三个工具档位的 `mise lock --check --platform linux-x64` 均通过。

## 断网后的实际使用

使用 `docker network disconnect bridge` 断开容器网络，并确认容器网络列表为空后执行：

- `dotfiles doctor --non-interactive --no-proxy`：通过。
- 真实交互 zsh：插件全部加载，建议、历史搜索和语法高亮可用，代理保持关闭。
- LazyVim 打开 Python 测试项目：Pyright、Ruff 都完成 LSP 初始化。
- 在安装 API 处拦截验证：没有自动安装插件、Mason 包或 Treesitter parser，未自动刷新 Mason 仓库。

## 覆盖边界与清理

这是 Ubuntu 的普通用户完整 dev 部署测试。Debian 实机、WSL 剪贴板与宿主代理自动探测、Windows 终端图形能力、systemd 服务和原生 Windows 安装未在本次容器验证中覆盖。其他档位验证了模板与锁文件，没有再分别做空机安装。

加解密使用临时生成的测试密钥，未读取实际私钥或解密仓库中的真实密文。网络仍可能中断，安装器会报错并允许重跑；此次修复不保证外部下载永不失败。

测试完成后删除两个一次性容器及专用密码、源码归档等临时状态，保留 Ubuntu 基础镜像和本机临时目录中的测试日志。现有 WSL 发行版与个人环境未改动。
