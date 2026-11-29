以下是审计时的历史快照，对照重构前提交 `93f07bd3129356394c12edb79bc49dff888bd9ae` 与重构检查点 `275d4e8`。主要比较原来的完整安装与默认 `dev` 档；`minimal`、`server` 的主动精简另列。审查日期：2026-11-28。后续修复与 2026-11-29 清理决定见文末；日常使用以 README 为准。

结论：软件主体、zinit 插件、LazyVim 编辑功能基本保留，但目前不是完全等价迁移。存在软件和补全遗漏、Node 项目版本兼容遗漏，以及升级流程未接完整的问题。此前的 Ubuntu 容器测试证明了当前清单可以安装和离线使用，并不等于已经证明全部旧功能都保留。

**需要优先补齐的部分**

| 项目 | 重构前 | 当前 | 实际影响 |
| --- | --- | --- | --- |
| `wget` | apt 安装 | 不在任何档位清单中 | 干净机器不再保证有这个命令；curl 不提供同名命令兼容 |
| 独立的 `tree` | apt 安装；交互式 zsh 另有 eza 别名 | 只保留 eza 别名 | 交互式输入 `tree` 仍有树形显示，但脚本里的 `tree`、`command tree` 以及 tree 专属参数没有保障 |
| chezmoi / tldr / gh 的 zsh 补全 | 显式生成 `_chezmoi`、下载 `_tldr`；gh 的 apt 包提供 `_gh` | 安装脚本只生成 `_uv`、`_uvx` | 首次部署缺少这些命令的专用补全；旧机器上残留的补全文件可能掩盖问题 |
| Node 项目版本自动识别 | `fnm env --use-on-cd --shell zsh` | mise 已激活，但未启用 `.nvmrc` / `.node-version` 兼容 | 原有项目版本文件被忽略，仍使用全局 Node |
| 工具升级后的配置同步 | 改版本后 `chezmoi apply` 同时触发安装并应用配置 | `dotfiles tools` 只安装；README 的维护步骤缺少 `dotfiles sync` | 新版本已经安装，用户全局 mise 配置仍可选择旧版本；doctor 按仓库清单检查也可能通过 |
| Treesitter parser 随插件升级更新 | 继承 LazyVim 的 Treesitter build 回调，更新 parser | 覆盖为 `build = false`，部署只调用 `ts.install(...)` | 新机可安装；已有 parser 会被 install 跳过，插件升级后不会自动更新到对应版本；仍可手动 `:TSUpdate` |

对应实现：`tools/catalog.json`；`scripts/dotfiles:160`；`dot_config/mise/config.toml.tmpl`；`dot_config/zsh/env.zsh:15`；`README.md:150`；`dot_config/nvim/lua/config/deployment.lua:38`；`scripts/nvim-install.lua:95`。

Node 问题已用锁定的 mise 2026.11.14 在隔离临时目录中复现，没有下载其他 Node，也没有修改日常环境：

| 项目文件内容 | 当前设置下 `mise current node` | 显式启用 Node 兼容后 |
| --- | --- | --- |
| `.nvmrc` 写入 `20.0.0` | `24.22.3` | `20.0.0` |
| `.node-version` 写入 `20.0.0` | `24.22.3` | `20.0.0` |

当前 `idiomatic_version_file_enable_tools` 的实际值为 `[]`。mise 可以实现该能力，缺的是本仓库的配置；不需要为了恢复它重新安装 fnm。相关行为与 [mise 官方说明](https://github.com/jdx/mise/blob/main/docs/lang/node.md) 一致。启用识别也不等于自动下载缺失版本，两项应分开处理。

Treesitter 问题由当前锁定的 LazyVim、nvim-treesitter 源码确认：LazyVim 原 build 回调调用 `TS.update`，而 `install_lang` 在 parser 已安装且未指定 force 时直接返回成功。本轮没有实际升级插件来制造不匹配状态；这是已确认的更新步骤缺失，不是声称现在已有语法高亮故障。

**完整软件清单对照**

| 原有软件 | 当前默认 dev 档 | 说明 |
| --- | --- | --- |
| zsh、tmux、jq、ncdu、unzip、curl、git、htop、btop | 保留，apt 安装 | 其中 jq/ncdu/htop/btop 从 server 档开始提供 |
| tree、wget | 遗漏 | 见上表 |
| gh | 保留，apt 改为 mise | 不再配置 gh apt 源；apt 包附带的补全未接上 |
| fzf、age、eza、bat、fd、ripgrep、yazi、lazygit、lazydocker、fastfetch、tealdeer | 保留，改由 mise 安装 | 这些工具原先固定的版本号保持一致；当前分布于不同档位 |
| Neovim | 保留，dev 默认安装 | 同为 0.12.2；AppImage 改成 tar 包，移除 AppImage/FUSE 依赖 |
| Starship、uv、zoxide | 保留，改由 mise 安装 | 从“首次运行官方安装器时取最新版”变为固定版本；uv 在 dev 档 |
| zinit | 保留 | 管理器和插件固定提交，部署时准备本地仓库，运行时使用 zinit 和 Turbo |
| fnm | 被 mise 替代 | 多版本管理能力可替代，但旧项目文件兼容未启用；旧 `fnm` 命令本身也不再存在 |
| age-keygen、ya、uvx | 保留 | 在 mise 安装产物及 shims 中确认存在，并非只保留主命令 |
| xclip | dev + WSL 保留 | 原先所有 WSL 都安装；现在 minimal/server + WSL 不再安装 |
| iotop | server/dev 档保留 | 原先由机器类型 server 决定；现在与档位绑定，WSL 的 dev 档也会安装 |

新增了明确的 Node/npm、tree-sitter CLI 安装，以及编译器、make、pkg-config 等部署依赖。旧版虽然安装 fnm，但没有自动安装具体 Node 版本；旧版也没有完整安装 Docker daemon、Nerd Font 或 Yazi 的全部可选预览依赖，不能把这些算作本轮删除的软件。

**被改变的默认行为和入口**

| 行为 | 重构前 | 当前 |
| --- | --- | --- |
| `chezmoi apply` / `update` | 配置同步会按 run_once/run_onchange 条件执行安装 hooks | 只同步配置；安装、插件准备另有 dotfiles 命令 |
| 默认 shell | 安装时尝试改成 zsh，必要时追加 `/etc/shells` | 必须传 `--set-shell` 或执行 `dotfiles shell`；不自动追加 `/etc/shells` |
| GitHub 登录辅助 | 检查 gh 登录，含尝试从 token 登录并 setup-git 的分支，失败提示手动操作 | 去掉整个 hook；自行 `gh auth login`，需要时 `gh auth setup-git` |
| GitHub token 环境变量 | 每次启动 zsh 从 gh 凭据中取 token，补充 GITHUB_TOKEN/GH_TOKEN/CHEZMOI_GITHUB_ACCESS_TOKEN | 不再自动导出；显式传入的 token 仍可由相应工具使用 |
| age 私密配置 | 默认 apply 包含密文，要求配置密钥 | 默认 secrets off；需要时显式启用；关闭时保留已有文件但不加载 |
| 密钥交互 | 可在终端隐藏回显粘贴 AGE-SECRET-KEY | 只询问现有密钥文件路径，提供校验和原子导入；原来的直接粘贴入口消失 |
| 机器类型交互 | 直接 chezmoi init 时可提示；安装入口会传入检测结果 | 通过自动检测、参数和本机保存的选择决定，不再提示选择 |
| `install.sh --no-apply` | 初始化但不 apply | 参数已移除；手动 git/chezmoi 仍可实现，但没有等价的一步入口 |
| `install.sh --one-shot` | 用于应用后删除 chezmoi 源/配置状态的临时部署 | 参数已移除；dotfiles 包装器现在依赖持久仓库路径 |
| 原有 CHEZMOI_* 入口变量 | CHEZMOI_REPO / CHEZMOI_AGE_KEY_FILE / CHEZMOI_AGE_KEY_PATH / CHEZMOI_MACHINE_TYPE | 没有兼容这些安装脚本变量；仓库入口改用 DOTFILES_REPO，其他选择使用参数/本机设置 |
| dry-run | 传给 chezmoi，能预览具体 apply；外围引导仍可能有写入 | install.sh 只输出部署计划，不执行；具体配置差异改看 chezmoi diff |
| sudo/依赖失败 | 一些步骤警告后跳过；core/release 安装则汇总失败 | 必需步骤返回失败；提供 --user-only 和 --non-interactive |
| 二进制位置 | 多数 CLI 直接放在 `~/.local/bin` | 由 mise 的版本目录和 shims 提供；脚本硬编码原路径会失效 |
| 非交互环境的工具 PATH | 依赖系统登录环境是否加入 `~/.local/bin` | 当前只在交互式 zsh 中配置 mise；独立 Bash、服务、SSH 命令不能假定继承其 PATH，应使用相应环境配置或 mise exec |
| 检查入口 | check.sh 包含针对当前 HOME 的 chezmoi dry-run | check.sh 主要是隔离回归测试，doctor 检查当前安装；实际配置差异另外查看 |

这些变化不应全部视为错误，但也不能声称与旧行为相同。尤其是 `--one-shot` 的缺失与用户允许删除旧环境清理代码是两件不同的事。

**代理逻辑变化**

- 原先非 WSL 会检查代理地址是否属于本机网卡，并在存在 dig 时查询公网 IP；判定是本机后改用 `127.0.0.1`。这套逻辑现在完全移除。配置中的公网地址若依赖这一步绕开 NAT 回环，直接照搬配置可能失效。现在可以为这台机器显式配置本机代理 URL，但不再自动等价处理。
- WSL 原先取 `/etc/resolv.conf` 的 nameserver 并探测端口，失败仍猜测 `:7897`；现在探测 localhost 和默认路由网关，失败返回错误。自动探测仍有，探测方法与失败策略变了。
- 旧版和新版都需要主动执行 `proxy-on`，不是本次才取消自动启用。新版新增显式 URL、本机 URL 文件、安装进程临时代理和代理参数。
- 终端启动时代理状态提示从默认开启改为需要显式设置 `ZSH_PROXY_NOTICE=1`。`proxy-status` 不再打印地址和各环境变量，只显示启用状态；`proxy-off` 不再清除 no_proxy/NO_PROXY。

**zsh 的保留项与小差异**

原有八个插件全部保留：fzf-tab、fzf-tab-source、fast-syntax-highlighting、zsh-autosuggestions、zsh-history-substring-search、forgit、fzf-git.sh、zsh-you-should-use。zinit 和 Turbo 也保留；即时补全和延迟加载的时序作了调整。没有依据据此宣称整体启动一定更快。

仍有以下差异：

- `zsh-plugins-update` 原来执行 `zinit update --all`，现在执行 `dotfiles plugins`，只恢复/安装锁定提交。名称看似“更新”，实际不再获取上游最新版；缺少与旧体验等价的版本更新入口。
- zoxide 初始化脚本的磁盘缓存被移除，改成每次启动执行 `zoxide init zsh`。功能仍在，但这项启动优化没有保留；fzf、Starship 的缓存仍在。
- uv/uvx 补全从 shell 启动时生成缓存改为部署时生成，功能保留。
- fzf-tab 的 vim/nvim 文件预览删除了 bat 失败时的 cat 回退；tldr 专用预览窗口 `right,70%` 被删除，使用通用布局。
- 删除了 fast-syntax-highlighting 的显式默认主题赋值；未把它判断为已证实的视觉功能损失。
- PATH 优先级调整为优先 mise/用户工具；原先同名的 `~/bin`、`~/.bin` 工具覆盖顺序发生变化。

aliases、历史设置、按键、shell options、completion 主配置、Starship 配置及本机 `local.zsh` 扩展保留。Yazi 的退出后切换目录函数也保留。

**LazyVim 的保留项与后续维护影响**

当前仍是官方 LazyVim + lazy.nvim，dev 档默认准备完整编辑器。原来的插件锁文件、键位、选项、自动命令、配色、Snacks 设置、语法列表及 json/toml/yaml/typescript/tailwind/python/docker/eslint/inc-rename extras 均保留；本地 Mason 工具声明只改了注释。

变化在于安装和更新时机：

- 首次启动缺少 lazy.nvim 时不再下载，而是提示 `dotfiles editor`；完整 dev 部署已经提前准备好依赖。
- 日常启动不自动补装缺失插件、LSP、parser，也不自动刷新 Mason registry；lazy.nvim 的自动更新检查被关闭。显式的 `:Lazy`、`:MasonInstall`、`:TSInstall` 等入口仍在。
- 新增插件或 LazyExtras 后不再享有旧版“声明后启动即自动补齐”的流程。部署还要求每个插件已有锁定提交，直接新增未锁定插件会遇到 `Plugin is not pinned`；应补上清晰的新增、生成锁文件、安装流程。
- Treesitter 的更新缺口见首表；这不是提前安装插件所必需的牺牲，可以保留显式部署并补回更新步骤。
- Mason config 被整体覆盖为只调用 setup，原 LazyVim 的“包安装成功后重触发 FileType”回调也被去掉。这一回调本身并不要求启动联网，应考虑恢复。是否导致每一种手动新增 LSP 都需要重新打开文件，本轮未逐个验证；此前 Python Pyright/Ruff 的离线初始化测试仍有效。

**明确按需求移除，以及未发生的删除**

- 清理 Sheldon、nvm、lsd 的旧代码，以及删除旧 private.toml 的规则已移除，符合用户明确允许旧环境清理为空的要求。这几个旧工具原本也不是当前基线会安装的软件。
- `.chezmoiexternal.toml` 原本只有注释占位，没有有效外部依赖，因此删除它不构成外部功能丢失。
- 加密代理文件原文保留，没有解密读取用户秘密；本轮比较的是密文字节与公开控制逻辑。
- 统一 LF 后逐文件比较，已确认 Yazi 配置、gh 配置、tealdeer 配置、Starship 配置、主要 zsh 设置及上述 Neovim 配置没有隐藏的内容删减。git status 中大量 M 来自换行格式。
- 原生 Windows、Linux ARM、macOS 的完整部署在基线里就不成立，本次没有把这些已支持的平台删掉。当前入口改为尽早拒绝不支持的平台。

建议先补齐软件/补全、Node 兼容、CLI 升级配置同步和 Treesitter 更新；再整理插件升级/新增流程，以及代理本机识别等体验选择。恢复这些能力可以继续使用 chezmoi + mise + zinit + LazyVim，无需重新更换框架。

本轮新增此对照记录，没有修改部署或用户运行配置。审查采用逐文件差异、软件及插件清单对照、已安装锁定依赖的源码检查和隔离 Node 版本选择复现；没有把“未发现更多差异”当作所有功能都经过实际操作验证。

**后续修复进度**

第一批已恢复 wget/tree、chezmoi/gh/tldr 补全和 Node 项目版本识别。验证：25 项行为测试及 ShellCheck 通过；在隔离 HOME 中实际安装补全并启动 zsh，五种专用补全均注册成功；实际 mise 验证 `.nvmrc` / `.node-version` 覆盖全局版本，移除项目文件后恢复全局版本。

第二批已接上工具安装后的 mise 配置同步和 doctor 的配置漂移检查，增加 `plugins --update`、`editor --update` 并明确锁文件记录流程。Treesitter 在部署时检查并更新已有 parser，交互式 `:Lazy update` 保留原更新回调；Mason 安装成功后重触发 FileType。验证包括：模拟仓库版本更新后 doctor 检测旧配置并由 tools 修复；实际 lazy.nvim + 本地 Git 远端验证锁定安装保持旧提交、显式升级写入新提交；隔离完整 dev HOME 中实际修复过期 Lua parser 和缺失的 query revision 文件，验证 35 个插件、17 个 Mason 包、29 种 parser；故障注入仍返回非零退出码。

第三批恢复旧私密代理配置的网卡/NAT 本机识别（查询有超时，显式 URL 优先）、脱敏代理状态和开关语义、zoxide 初始化缓存、fzf-tab 两项预览设置、WSL 各档位 xclip、`--no-apply` 及旧 CHEZMOI_* 入口变量。新增回归验证代理地址精确匹配、NAT 分支、显式 URL 不被改写、状态不泄露认证、缓存命中及旧时间戳下的版本路径切换、仅初始化时不部署用户配置。

保留的设计选择：`--one-shot` 仍移除，调用时在下载前明确报错，因为现在的 dotfiles 命令需要持久仓库；密钥交互仍只接收文件路径；默认 shell、GitHub 登录和 token 导出保持显式；私密配置默认关闭；CLI 安装位置由 mise 管理；普通启动不下载插件和项目运行时。以上不是未完成的修复。未承诺恢复 fast-syntax-highlighting 的强制主题赋值或旧 PATH 覆盖顺序。

三批修复完成后的验证：32 项测试（包括实际 mise 和 lazy.nvim 的可选集成测试）及 ShellCheck 全部通过；另在隔离 HOME 中验证了真实 `--no-apply` 初始化。日常 WSL 配置没有部署本次改动，也没有再次声称执行了完整的干净容器安装；新机容器记录对应前面的重构检查点，后续验证着重覆盖新增兼容和维护路径。

**2026-11-29：移除旧版兼容层**

按用户要求，新版不再承担旧安装接口的兼容。移除 `CHEZMOI_REPO`、`CHEZMOI_MACHINE_TYPE`、`CHEZMOI_AGE_KEY_FILE`、`CHEZMOI_AGE_KEY_PATH`，以及 `--no-apply`、专门为其增加的 `init` 命令、`--one-shot` 专属错误分支和 `zsh-plugins-update` 包装函数。安装入口在下载前统一拒绝未知参数；配置选择使用当前命令行参数和本机 settings。

私密代理配置统一使用 `PROXY_URL`，去掉 `PROXY_SERVER_IP` / `PROXY_PORT` / `PROXY_SERVER_LOCAL` 转换和网卡、公网 IP 猜测。代理在当前机器时直接填写 localhost URL；WSL 无配置时的 localhost / 默认网关探测继续保留。现有密文没有解密或改写，使用 age 私密代理时应通过 `chezmoi edit` 按 README 设置 `PROXY_URL`。

保留 wget/tree、命令补全、Node 项目版本识别、zinit/LazyVim、显式升级入口、解析器修复、启动缓存等实际功能。相应测试覆盖新版入口、URL 优先级和脱敏，不再模拟旧安装接口或旧工具目录。

清理后 32 项测试（含实际 mise 和 lazy.nvim 的隔离集成测试）、生成清单检查、脚本语法检查及 ShellCheck 全部通过。运行代码、README 和测试中已无上述旧入口、变量或代理字段；历史审计内容保留用于说明决策变化。
