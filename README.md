# 🏠 Dotfiles

> 面向 **Debian / Ubuntu x86_64**（含 WSL、服务器与桌面环境）的个人开发环境配置，基于 `chezmoi` + `mise` + `zinit` + `LazyVim` 构建。

设计上将**配置同步**与**环境安装**解耦：`chezmoi` 仅负责管理与渲染配置文件，软件工具、Zsh 插件与编辑器依赖统一由内置的 `dotfiles` 命令分阶段安装与校验，重跑幂等、开箱即用。

## ✨ 核心组件

| 组件 | 工具 | 说明 |
| --- | --- | --- |
| 配置管理 | [chezmoi](https://www.chezmoi.io/) | 跨机器同步配置文件、模板渲染，支持可选 `age` 密文 |
| 工具链管理 | [mise](https://mise.jdx.dev/) | 统一管理 CLI 工具与 Node.js，基于锁文件复现版本并校验 SHA256 |
| Shell | `zsh` + [zinit](https://github.com/zdharma-continuum/zinit) | 模块化配置 + Turbo 延迟加载，预配 9 个交互插件和额外命令补全 |
| 提示符 | [Starship](https://starship.rs/) | 跨平台终端提示符，开箱呈现 Git、语言版本与耗时状态 |
| 编辑器 | Neovim + [LazyVim](https://www.lazyvim.org/) | `dev` 档默认安装，内置常用语言 Extras、Mason 与 Treesitter |
| 文件管理 | [Yazi](https://yazi-rs.github.io/) | 终端文件管理器，支持 `y` 命令退出时同步 Shell 工作目录 |
| 部署工具 | `dotfiles` CLI | 负责环境安装、组件升级与离线自检（`dotfiles doctor`） |

## 🚀 快速开始

> 支持 **Debian / Ubuntu x86_64**（含 WSL、服务器与桌面环境），首次部署需预装 `git`、`curl` 与 `ca-certificates`。

**已经部署过重构前版本的机器**：请先按[旧机器迁移指南](docs/migration-from-legacy.md)备份并预览，再通过新版 `dotfiles install` 迁移。旧的 chezmoi 数据需要重新初始化，不能只运行 `chezmoi update`；原有 age 代理字段和 fnm 环境也需要单独处理。验收后可用 `python3 scripts/retire-legacy.py` 预览并清理已经被替代的旧工具。

### 方式一：克隆仓库安装（推荐）

```bash
git clone https://github.com/Jerry-FaGe/dotfiles.git ~/.local/share/chezmoi
cd ~/.local/share/chezmoi
./dotfiles install
```

默认安装 `dev` 完整开发环境；若用于云服务器或轻量环境，可指定 `--profile server` 或 `--profile minimal`。如需使用 Fork、其他分支或自定义目录，直接在 `git clone` 时指定即可。

### 方式二：一键脚本引导安装

不预先克隆时，也可以直接通过 `curl` 获取引导入口（会自动克隆仓库到 `~/.local/share/chezmoi`）：

```bash
curl -fsSL https://raw.githubusercontent.com/Jerry-FaGe/dotfiles/main/dotfiles | bash -s -- install
```

> [!TIP]
> - **先预览再安装**：使用本地仓库时可加 `--dry-run` 预览执行阶段，不会联网、修改文件或触发 `sudo`：
>   ```bash
>   ./dotfiles install --profile server --dry-run
>   ```
> - **断点续装**：安装过程分阶段执行，如果某一步因网络中断失败，直接重跑同一条命令即可继续补齐。

完整安装会在验证 Zsh 正常启动后，自动将当前账户的登录 Shell 切换为 `zsh`（若传入 `--user-only` 则保留原 Shell）。安装完成后，在任意目录都可直接使用 `dotfiles` 命令；重新打开终端或运行 `exec zsh` 即可进入新环境。

<details>
<summary>常用安装参数说明（点击展开）</summary>

| 参数 | 说明 |
| --- | --- |
| `--profile minimal\|server\|dev` | 完整安装时选择并保存档位（默认 `dev`） |
| `--user-only` | 跳过 `apt-get` 且不修改登录 Shell（需预装基础系统依赖，`dev` 档另需 `cc` 和 `make`） |
| `--age-key FILE\|off` | 完整安装或 `install config` 时导入 `age` 私钥，或停用私密配置（默认 `off`） |
| `--dry-run` | 预览 `install` 执行计划，不做任何下载或修改 |
| `--proxy URL` / `--proxy-file FILE` | 安装或更新时使用的临时 HTTP(S) 代理（含凭据的 URL 建议写入文件再传入） |
| `--non-interactive` | 禁用交互提示（未连接控制终端时自动启用） |

</details>

## 📦 安装档位与内置工具

环境按使用场景划分为三个递进档位；在 WSL 环境下会自动识别系统并额外安装 `xclip` 以支持剪贴板互通。

| 档位 | 系统包（`apt`） | CLI 与运行时（`mise`） | 附加内容 |
| --- | --- | --- | --- |
| `minimal` | `zsh`, `tmux`, `git`, `curl`, `wget`, `tree`, `python3`, `tar`, `gzip`, `unzip`, `iproute2`, `util-linux`, `ca-certificates` | `fzf`, `ripgrep` (`rg`), `bat`, `fd`, `eza`, `starship`, `zoxide` | 模块化 Zsh 配置 + zinit 插件 |
| `server` | 包含 `minimal` + `jq`, `ncdu`, `htop`, `btop`, `iotop` | 包含 `minimal` + `gh`, `yazi`, `lazygit`, `fastfetch`, `tealdeer` (`tldr`), `age` | — |
| `dev`（默认） | 包含 `server` + `build-essential`, `pkg-config` | 包含 `server` + `neovim`, `uv`, `lazydocker`, `node` (`npm`), `tree-sitter` | LazyVim + Mason 工具 + Treesitter |

> [!NOTE]
> 选定档位保存在 `~/.config/dotfiles/settings`。日后切换档位只需运行 `dotfiles install --profile <档位>`（切到更精简的档位不会删除此前已安装的工具）。

### 开箱终端体验

- **Zsh 插件**（锁定提交并由 `zinit` 同步 / Turbo 加载）：`fzf-tab`、`fzf-tab-source`、`zsh-autopair`、`zsh-autosuggestions`、`zsh-history-substring-search`、`fast-syntax-highlighting`、`forgit`、`fzf-git.sh`、`zsh-you-should-use`。
- **符号配对**：Vi 插入模式下自动补齐括号、引号和反引号；重复输入闭合符号会跳过，空配对按退格会一起删除。保留 `fzf-tab` 的 Tab 补全。
- **命令补全**：`zsh-completions` 补充 `age`、`node` 等命令的补全定义，保留系统和工具自身生成的补全优先级。
- **常用别名与增强**：
  - 文件查看与列举：`ls` / `ll` / `la` / `tree` → `eza`；`cat` → `bat`
  - 高频工具缩写：`vi` / `vim` → `nvim`；`lg` → `lazygit`；`lzd` → `lazydocker`；`man` → `tldr`
  - 实用命令：`y`（启动 `yazi`，退出时自动切换 Shell 目录）、`iplocal`、`ipexternal`
  - 交互增强：开启 Vi 编辑模式（`bindkey -v`），`Ctrl+T` / `Alt+C` 集成 `fzf` + `bat` / `eza` 预览
- **Node.js 项目版本识别**：进入包含 `.nvmrc` 或 `.node-version` 的项目目录时，由 `mise` 自动切换对应版本（若本地尚未安装该版本，执行一次 `mise install` 即可）。
- **速查手册**：仓库内置中文速查表供随时查阅 —— [LazyVim 速查表](dot_config/nvim/CHEATSHEET.zh-CN.md) · [Yazi 速查表](dot_config/yazi/CHEATSHEET.zh-CN.md)。

## 🛠️ 日常命令

### `dotfiles` 环境管理

| 命令 | 用途 |
| --- | --- |
| `dotfiles install` | 按当前档位完整部署或修复环境（支持断点重跑） |
| `dotfiles install config` | 重新同步配置文件（可配合 `--age-key` 启用或关闭私密配置） |
| `dotfiles install tools\|plugins\|editor` | 按锁定版本单独安装或修复对应组件（`editor` 仅支持 `dev` 档） |
| `dotfiles update tools\|plugins\|editor` | 刷新对应组件的仓库锁文件并安装更新（升级工具需先编辑 `tools/catalog.json`） |
| `dotfiles doctor` | 离线检查工具链、`mise` 配置同步状态与 Zsh 启动是否正常 |

> [!TIP]
> 日常仅修改受管配置文件后直接运行 `chezmoi apply` 即可；`dotfiles install <组件>` 等单项命令会自动沿用本机已保存的档位。

### `chezmoi` 配置操作

| 命令 | 用途 |
| --- | --- |
| `chezmoi diff` | 预览本地配置与仓库模板之间的差异 |
| `chezmoi apply` | 仅同步配置文件到 `$HOME`（不触发任何软件安装） |
| `chezmoi update` | 拉取远程仓库更新并应用配置 |
| `chezmoi edit <目标文件>` | 编辑受管配置文件，例如 `chezmoi edit ~/.config/zsh/aliases.zsh` |

> GitHub CLI 登录请独立执行 `gh auth login`，公开下载与配置同步不依赖 GitHub 登录状态。

## 🌐 网络代理

### 安装与更新时使用临时代理

`dotfiles` 会自动继承标准代理环境变量，也可以通过参数只为当前命令指定临时 HTTP(S) 代理（会自动传递给 `sudo apt-get`，不会写入配置文件）：

```bash
# 通过参数传入
dotfiles install --proxy http://127.0.0.1:7897

# 或从单行 URL 文件读取（避免在命令历史中暴露地址或凭据）
dotfiles update plugins --proxy-file ~/.config/dotfiles/proxy
```

通过 `curl` 引导安装时，可在子 Shell 中临时导出代理变量，退出子 Shell 后即恢复原环境：

```bash
(
  export http_proxy=http://127.0.0.1:7897 https_proxy=http://127.0.0.1:7897
  curl -fsSL https://raw.githubusercontent.com/Jerry-FaGe/dotfiles/main/dotfiles | bash -s -- install
)
```

### 日常 Shell 代理开关

```bash
proxy on [URL]   # 开启代理
proxy status     # 查看当前状态（自动隐藏账号密码与路径；直接运行 proxy 效果相同）
proxy off        # 关闭代理并清除相关环境变量
```

自动启用按机器独立设置，默认关闭：

```zsh
proxy auto on      # 以后打开交互式 Zsh 时自动启用代理
proxy auto off     # 关闭自动启用
proxy auto status  # 查看本机的自动启用开关；proxy auto 效果相同
```

`proxy auto` 只修改启动偏好；当前会话仍用 `proxy on` / `proxy off` 控制。例如立即启用并记住偏好，依次运行 `proxy auto on` 和 `proxy on`。关闭时可依次运行 `proxy auto off` 和 `proxy off`，避免新 Shell 继承当前会话已有的代理变量。

开关以权限 `600` 保存在本机 `~/.config/dotfiles/proxy-auto`，由 chezmoi 忽略；各机器调整不会修改仓库、产生 `chezmoi diff`，也不会被 `chezmoi apply` 覆盖。自动启用沿用下面的地址查找顺序，保留从父进程继承的代理变量；找不到地址时提示错误并继续启动终端。非交互脚本不会读取此开关，也不会启动代理客户端或系统服务。

不传参数调用 `proxy on` 时，按以下顺序自动查找代理地址：
1. 本机配置文件 `~/.config/dotfiles/proxy`（纯文本单行 URL，建议权限 `600`）
2. 可选的 `age` 加密私密配置（`~/.config/zsh/proxy.private.zsh`）
3. **WSL 自动探测**：依次检测 `127.0.0.1` 与默认路由网关（`ip -4 route show default`）上的常见端口（`7897`、`7890`、`7891`）
   - **Mirrored 模式**通常使用 `127.0.0.1` 即可；
   - **NAT 模式**需在 Windows 代理客户端开启「允许局域网连接」。

Zsh 启动时会打印一行代理状态提示，可在 `~/.config/zsh/local.zsh` 中加入 `export ZSH_PROXY_NOTICE=0` 关闭。

## 🔐 个性化定制与私密配置

### 本机私有扩展（不入库）

- `~/.config/zsh/local.zsh`：放置仅属于当前机器的 `alias`、函数、`PATH` 或环境变量，`chezmoi` 会自动忽略此文件。
- `~/.config/dotfiles/proxy`：保存仅当前机器使用的代理 URL。
- `~/.config/dotfiles/proxy-auto`：由 `proxy auto on/off` 保存本机自动启用偏好，不随 dotfiles 同步。

### 可选 `age` 加密配置

公开配置默认无需密钥。如果需要同步仓库内的加密代理配置，可在初次安装或后续随时导入密钥：

```bash
# 安装时直接导入密钥
./dotfiles install --age-key /path/to/key.txt

# 或在已安装公开配置后单独启用
dotfiles install config --age-key /path/to/key.txt
```

导入前会先用该密钥校验仓库密文，验证通过后才会以 `600` 权限保存到 `~/.config/chezmoi/key.txt`。

编辑私密代理配置：

```bash
chezmoi edit ~/.config/zsh/proxy.private.zsh
chezmoi apply
```

文件内容为单行配置：

```zsh
PROXY_URL='http://127.0.0.1:7897'
```

如需在某台机器停用私密配置，执行 `dotfiles install config --age-key off` 即可（会停止加载但保留本地已有文件）。

## 🔧 维护与测试

### 升级工具版本

所有受管工具的版本与档位定义均集中于 [`tools/catalog.json`](tools/catalog.json)（`chezmoi` 与 `mise` 本身的引导版本定义在 [`scripts/bootstrap-versions.sh`](scripts/bootstrap-versions.sh)）：

```bash
# 修改 tools/catalog.json 后执行：
dotfiles update tools   # 重新生成各档位清单与 mise.lock，并安装当前档位
dotfiles doctor         # 检查本地环境与锁文件一致性
```

> 完成后记得检查并提交更新后的 `tools/profiles/*` 文件。

### 升级 Zsh / LazyVim 插件

- **Zsh 插件**：运行 `dotfiles update plugins` 更新 [`tools/zsh-plugins.lock`](tools/zsh-plugins.lock)，审查差异后提交。
- **LazyVim 插件**：编辑 [`dot_config/nvim/`](dot_config/nvim) 中的配置，或在 Neovim 内通过 `:LazyExtras` 增删语言支持后运行 `chezmoi add ~/.config/nvim/lazyvim.json`，再执行 `dotfiles update editor` 更新并写回 `lazy-lock.json`。

### 运行本地测试

```bash
bash check.sh
# 如 chezmoi 不在 PATH 中，可手动指定二进制路径：
CHEZMOI_TEST_BIN=/path/to/chezmoi bash check.sh
```

`check.sh` 会在隔离的临时 `$HOME` 中检查生成清单、Bash/Zsh 语法、ShellCheck、模板渲染与离线回归测试，不会修改当前用户环境。验证记录包括[新机容器部署](docs/validation-2026-11-29.md)、[旧环境隔离迁移](docs/validation-migration-2026-12-03.md)和[实际 WSL 迁移](docs/validation-wsl-migration-2026-12-03.md)，各自记录了对应版本及覆盖范围。

本机已安装与锁文件一致的 Zsh 插件时，还会复制插件到临时目录，验证首个提示符的自动建议、快捷键高亮、补全优先级和 fzf 预览样式，并拦截下载命令以检查空缓存启动不联网。高亮主题从锁定插件的本地文件初始化。未安装时跳过这两项交互回归；也可用 `DOTFILES_ZINIT_TEST_HOME=/path/to/zinit` 指定插件目录。

## 📁 仓库结构

```text
dotfiles/
├── dotfiles                      # 仓库、远程安装与日常管理共用的入口
├── check.sh                      # 离线测试与语法检查入口
├── dot_zshrc.tmpl                # Zsh 主入口模板
├── dot_config/                   # 受 chezmoi 管理的配置源（同步至 ~/.config/）
│   ├── zsh/                      # 模块化 Zsh 配置（env、options、aliases、plugins、proxy 等）
│   ├── nvim/                     # LazyVim 配置与中文速查表
│   ├── yazi/                     # Yazi 配置与中文速查表
│   ├── mise/                     # mise 配置与锁文件模板
│   ├── starship.toml             # Starship 提示符配置
│   ├── tealdeer/                 # tldr 配置
│   └── gh/                       # GitHub CLI 配置
├── dot_local/bin/                # 生成 ~/.local/bin/dotfiles 可执行入口
├── scripts/
│   ├── deploy.sh                 # 安装阶段和组件操作
│   ├── lib.sh                    # sudo 提权、mise 调用与校验下载等公共函数
│   ├── bootstrap-versions.sh     # chezmoi 与 mise 引导版本及 SHA256
│   ├── generate-profiles.py      # 从 catalog.json 生成各档位清单
│   ├── nvim-install.lua          # LazyVim / Mason / Treesitter 无人值守安装
│   ├── update-zsh-lock.py        # 升级并原子更新 zsh-plugins.lock
│   └── retire-legacy.py          # 一次性旧工具清理（默认仅预览）
├── tools/
│   ├── catalog.json              # 工具版本、apt 依赖与档位定义总表
│   ├── zsh-plugins.lock          # Zsh 插件仓库与锁定 commit
│   └── profiles/                 # 自动生成的 minimal / server / dev 清单与锁文件
├── tests/                        # 隔离单元测试与编辑器升级测试
└── docs/                         # 重构对比与容器功能验证记录
```
