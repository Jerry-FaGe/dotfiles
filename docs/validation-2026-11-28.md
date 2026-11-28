# Ubuntu 新机部署验证（2026-11-28）

结论：Ubuntu 24.04 的隔离容器内，完整 dev 部署、实际 sudo 密码交互、重复部署和断网使用均通过。测试过程中发现并修复了 lazy.nvim 恢复版本时可能误报成功的问题。

## 测试环境

- 官方 `ubuntu:24.04`，Linux amd64。
- 平台 manifest：`sha256:9a04f13b3f80ef056361e30868593b1cfd2279fe19e4081cb93a90bf56819d6a`。
- 本地 image ID：`sha256:f299af19e8972fb5363de419b11319b30bfdd93048a567b0e4d933c46bcef8a8`。
- 新建普通用户 `deployer`，初始 shell 为 Bash，属于 sudo 组，sudo 要求密码。
- 基础镜像仅预装 sudo 以模拟普通 Ubuntu 用户；其他系统依赖均由安装器补齐。
- 将当前未提交的工作区复制进容器，未挂载日常 HOME、私钥或已有工具/插件缓存。
- 选择 `--profile dev --machine-type server --secrets off`，同时验证 `--set-shell`。

Docker 守护进程使用了过期的 WSL 宿主代理地址，直接 pull 返回 `unexpected EOF`。使用当前可达的临时代理，通过 crane 从官方 registry 下载镜像，再由 `docker load` 导入；未修改宿主 Docker 配置或重启服务。

Ubuntu 默认 apt 源在该网络下速度很低。第一次运行在下载阶段用 SIGINT 中断，仅在容器内换成中科大镜像后重跑，保留官方 Ubuntu 签名校验。续跑约 180 秒，包含剩余系统包及全部用户工具、插件的新下载；这个时间不能当成默认源下的全新安装基准。

## 已验证的行为

| 项目 | 结果 |
| --- | --- |
| 无交互且无 sudo 凭据 | 非零退出，未部署用户配置 |
| 实际 sudo 密码 | 通过伪终端输入容器专用临时密码，成功提权 |
| 临时代理 | apt、引导工具、mise、Git、Mason 下载均成功；未保存为日常代理 |
| 系统包 | dev 清单的 18 个系统包全部安装 |
| CLI | 18 个锁定版本工具通过 `doctor` |
| zsh | zinit 和 8 个插件提交与锁文件一致，登录 shell 切换为 `/usr/bin/zsh` |
| Neovim | 35 个插件提交与 `lazy-lock.json` 一致，锁文件未被安装过程改写 |
| Mason | 17 个工具安装并验证 |
| Treesitter | 配置的所有 parser 可用，实际安装 29 种语言 |
| 重复完整部署 | 成功，无配置冲突；18 个 CLI 无需重装 |
| 错误版本修复 | 在容器中故意切换 lazy.nvim 提交后，`dotfiles editor` 恢复到锁定版本 |
| 故障注入 | 模拟 lazy runner 分支解析失败，返回退出码 1，未报成功 |
| 回归检查 | 23 项 Python 测试、生成清单检查和 ShellCheck 通过 |

断开容器的 Docker bridge 网络后再次验证：

- `dotfiles doctor --non-interactive --no-proxy` 通过。
- 真实交互 zsh 正常加载所有插件，建议、历史搜索、高亮可用。
- LazyVim 正常打开测试 Python 项目，Pyright 和 Ruff LSP 均完成初始化。
- 在安装 API 处增加拦截，确认没有自动安装插件、Mason 包或 Treesitter parser，也未自动刷新 Mason 仓库。

Treesitter 上游日志显示的 `Installed 32/32 languages` 包含依赖展开产生的重复项。此前将该日志直接称为 32 种解析器不准确；实际安装目录和 API 返回的是 29 种，配置需求均满足。

## 本次修复

- 为按提交号引导的 lazy.nvim 显式声明 `main` 分支，避免缺少默认分支信息时 restore 流程异常。
- 只对偏离锁定版本的插件执行 restore；订阅 runner 错误，检查未完成任务，并逐个核对最终提交号。
- zsh 健康检查通过伪终端执行，避免非终端环境中的 ZLE 警告。
- 增加 `tests/editor-runner-failure.lua`，供已安装 dev 的隔离环境执行故障回归。

## 覆盖边界

本次是 Ubuntu Linux 容器验证，不覆盖 WSL 剪贴板、Windows 终端图形能力、systemd 服务或原生 Windows 安装；也未使用真实 age 私钥。私密配置仍由独立回归测试覆盖。Debian CI 尚未在本次本地测试中运行。

测试结束后删除一次性容器及其专用密码文件，保留 Ubuntu 基础镜像和本机临时目录中的测试日志。现有 WSL 发行版及日常用户配置保持原状。
