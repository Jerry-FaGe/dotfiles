# Dotfiles

Debian / Ubuntu x86_64（含 WSL）的个人开发环境。当前实现 Linux 安装；原生 Windows 适配留待后续。

- **chezmoi**：配置同步、模板和可选 age 密文。
- **mise**：固定版本的 CLI、Node，以及下载校验；不再维护逐个 GitHub 下载脚本。
- **zinit**：zsh 插件管理和 Turbo 延迟加载；保留常用交互增强。
- **LazyVim + lazy.nvim**：Neovim 的完整配置与插件管理，dev 档默认安装。
- **dotfiles**：代理、权限、安装顺序、插件准备、诊断。

`chezmoi apply` 只同步配置，不装软件、不改默认 shell、不清理旧目录。没有旧环境迁移步骤。

## 开始使用

在新机器上准备 `git`、`curl`、CA 证书，下载仓库后执行：

```bash
git clone https://github.com/Jerry-FaGe/dotfiles.git ~/.local/share/chezmoi
cd ~/.local/share/chezmoi
bash install.sh --profile dev
```

安装成功后重新打开终端，或 `exec zsh`。需要更改登录 shell 时，显式执行 `dotfiles shell`，也可首次传入 `--set-shell`。

推荐先查看计划：

```bash
bash install.sh --dry-run --profile dev
```

这里的 dry-run 不联网、不写入、不导入密钥、不调用 sudo，仅展示阶段。要预览具体配置差异，初始化后运行 `chezmoi diff`。

也支持管道入口：

```bash
curl -fsSL https://raw.githubusercontent.com/Jerry-FaGe/dotfiles/main/install.sh | bash -s -- --profile dev
```

本地执行始终使用当前 checkout；远程入口默认克隆到 `~/.local/share/chezmoi`。已有 checkout 不会被自动 pull/reset，先自行更新。远程入口支持 `--repo`、`--branch`、`--source`。

`bash install.sh --no-apply` 只准备 chezmoi/mise 并保存本机选择，稍后再运行完整安装；此阶段不安装 apt 包、CLI 或插件，也不部署 zsh/编辑器配置。继续兼容旧的 `CHEZMOI_REPO`、`CHEZMOI_MACHINE_TYPE`、`CHEZMOI_AGE_KEY_FILE`、`CHEZMOI_AGE_KEY_PATH` 环境变量，命令行参数优先。`--one-shot` 仍不支持，因为后续 dotfiles 命令需要保留仓库；使用它会在任何下载前说明替代方式。

## 临时代理

代理必须在最早一次下载之前可用。没有认证的代理可以这样用：

```bash
# 对 clone、curl 和后续所有子进程生效；退出此 subshell 即恢复。
(
  export http_proxy=http://127.0.0.1:7897
  export https_proxy="$http_proxy"
  git clone https://github.com/Jerry-FaGe/dotfiles.git ~/.local/share/chezmoi
  bash ~/.local/share/chezmoi/install.sh --profile dev
)

# 已经有 checkout 时：
bash install.sh --proxy http://127.0.0.1:7897
```

`--proxy-file PATH` 从一个仅含代理 URL 的本地文件读取地址，适用于不希望参数出现在命令历史中的场景；`--no-proxy` 取消继承的代理。安装入口接受 HTTP(S) 代理，支持 HTTPS CONNECT，显式传递给提权后的 apt；不把临时代理写进 shell 或系统配置。

WSL mirrored 模式通常使用 `127.0.0.1`；NAT 模式需要 Windows 的可达宿主地址和代理软件允许局域网连接。可以用 `ip -4 route show default` 查看网关。DNS nameserver 不再被当成宿主地址。

日常 shell 中：

```bash
proxy-on http://HOST:PORT
proxy-status
proxy-off
```

`proxy-on` 也可从 `~/.config/dotfiles/proxy` 读取一行 URL（建议权限 600）。没有配置时，WSL 尝试 localhost 和默认网关的常见端口；探测失败不会设置一个猜测地址。它不会自动启用，也不依赖 age 密钥。

旧私密配置使用 `PROXY_SERVER_IP` 时，会恢复本机网卡地址识别；系统已有 `dig` 时还会用最多 3 秒的 DNS 查询识别云服务器公网地址，命中后使用 localhost。可设置 `PROXY_SERVER_LOCAL=1` 明确指定本机；显式 URL 和本机 URL 文件始终按原地址使用。`proxy-status` 显示地址但隐藏认证及路径，`proxy-off` 同时清除代理和绕过列表。默认显示简短启动状态，设置 `ZSH_PROXY_NOTICE=0` 可关闭；启动提示本身不联网。

## 档位和权限

| 档位 | 内容 |
| --- | --- |
| `minimal` | zsh/tmux、wget/tree、fzf、rg、fd、bat、eza、Starship、zoxide |
| `server` | minimal + gh、Yazi、lazygit、fastfetch、tldr、age 和系统监控工具 |
| `dev`（默认） | server + Neovim/LazyVim、Node/npm、uv、lazydocker、tree-sitter 和编译依赖 |

平台类型 `wsl/server/desktop` 自动检测，也可用 `--machine-type` 指定；平台与工具档位独立。选择保存到本机配置，后续命令复用。

WSL 各档位均保留 xclip。默认登录 shell 仍由 `--set-shell` / `dotfiles shell` 显式切换，GitHub 登录仍使用 `gh auth login`，age 仍默认为可选。

Node 保留 `.nvmrc` / `.node-version` 项目版本识别；进入目录时由 mise 选择已安装版本，缺失版本需显式运行 `mise install`。部署会准备 chezmoi、gh、tldr、uv/uvx 的 zsh 补全（按档位），其中 tldr 的补全资产也校验 SHA256。

```bash
bash install.sh --profile server --machine-type server
bash install.sh --user-only --profile minimal
bash install.sh --non-interactive --profile dev
```

默认按实际安装状态补齐 apt 包。普通用户需要 sudo 时从真实终端输入密码；root 直接安装。`--non-interactive` 不等待输入，权限或密钥不足立即失败。`--user-only` 跳过所有 apt 操作，必需的系统命令仍须预装；dev 还需要 C 编译器和 make。

必需步骤失败会返回非零状态。修复网络或权限后重跑同一条命令即可；没有 run_once/run_onchange 成功缓存。重跑不会删除旧软件或私人配置。

## 可选私密配置

默认 `--secrets off`：公开配置完整可用，WSL 不需要密钥。现有代理密文保留在仓库，只有主动启用 age 时才部署：

```bash
bash install.sh --age-key-file /path/to/key.txt
# 或已经安装过公开配置：
dotfiles sync --age-key-file /path/to/key.txt
```

先使用候选密钥校验实际密文，再原子替换本机密钥；无效密钥不会覆盖旧密钥。默认位置 `~/.config/chezmoi/key.txt`，可用 `--age-key-path /absolute/path` 改变，并同步写入 chezmoi 配置。已有密钥同样会验证。

密钥在交互环境缺失时只询问现有密钥文件路径，不要求在终端粘贴密钥内容。无终端时提供参数，或选择公开配置。

编辑已经纳管的私密代理配置：

```bash
chezmoi edit ~/.config/zsh/proxy.private.zsh
chezmoi apply
```

chezmoi 自动解密编辑并重新加密。配置支持优先使用的 `PROXY_URL`，也兼容原有 `PROXY_SERVER_IP`、`PROXY_PORT` 和本机识别逻辑。

`dotfiles sync --secrets off` 停止管理和加载该私密配置，保留本机已有文件。密码管理器集成尚未加入，可在需要更多共享秘密时追加。

## 日常命令

```bash
chezmoi diff           # 配置预览
chezmoi apply          # 只同步配置
chezmoi update         # 拉取仓库并同步配置，不安装新工具版本

dotfiles tools        # 安装/修复锁定工具，并同步 mise 配置使版本生效
dotfiles sync         # 更新本机选择并同步配置
dotfiles plugins      # 安装/修复锁定的 zinit 和 zsh 插件，并同步插件锁
dotfiles plugins --update # 显式升级 zinit/插件，并更新仓库锁文件
dotfiles doctor       # 检查工具、依赖和 shell 能否启动
dotfiles shell        # 显式更改登录 shell
dotfiles editor       # 重试/补齐 LazyVim 插件和开发工具
dotfiles editor --update # 显式升级/新增编辑器插件，更新 parser 并记录锁文件
```

这些命令支持相同的临时代理参数。GitHub 登录单独运行 `gh auth login`；公开下载与配置同步不以登录为前提。shell 不再自动导出 gh token。

切换档位建议运行 `bash install.sh --profile NAME`，同时处理系统依赖、用户工具和配置。切换到较小档位会改变选择，不自动卸载工具或删除已经部署的配置。

## 插件与编辑器

zinit 和插件提交记录在 `tools/zsh-plugins.lock`，部署到标准的 `~/.local/share/zinit/zinit.git` 和 `~/.local/share/zinit/plugins`。安装命令提前准备仓库，随后由 zinit 加载和调度插件。存在已跟踪文件的本地修改时安装命令会停止；zinit 自身生成的元数据和字节码不阻塞重跑。

保留 zoxide 初始化缓存、fzf-tab 的文件预览回退和 tldr 专用预览布局。zoxide 缓存同时检查程序路径和时间戳，mise 切换版本后会重新生成。

Tab 补全在首个提示符前就绪；autosuggestions、历史搜索和高亮用 Turbo `wait'0a'` / `wait'0b'` 调度，Git 辅助插件延后加载。`zinit times` 可以查看各插件的加载耗时。延迟加载改善的是提示符就绪时间，总耗时仍取决于插件和机器，不能仅凭使用 zinit 就认定更快。普通启动不自动下载缺失插件。`dotfiles plugins` 安装清单里的提交并同步插件锁；`dotfiles plugins --update`（或 `zsh-plugins-update`）查询上游新提交、更新锁文件并安装。新增插件时在清单添加名称、仓库、提交和入口；运行命令后重新打开 zsh，审查并提交锁文件差异。

dev 档默认安装完整 LazyVim，继续使用官方 LazyVim 配置和 lazy.nvim；没有自制编辑器框架。Neovim 使用 tar 包，无 AppImage/FUSE 依赖。编辑器准备分为插件、Mason 工具、Treesitter parser 三个阶段，每阶段限时 15 分钟，等待安装完成并检查结果；失败后可重跑安装命令或 `dotfiles editor`。Mason 清单包含本地配置和已启用语言 extras 所需的 LSP。

只有显式传入 `--skip-editor` 时才跳过本次编辑器准备；此时如果尚未安装插件，Neovim 会进入基础界面并提示 `dotfiles editor`。minimal/server 档默认不安装编辑器。

普通启动不自动安装缺失插件、LSP 或 parser，也不自动刷新 Mason 仓库。主动执行 `:MasonUpdate`、`:MasonInstall`、`:TSInstall` 等命令仍可安装。`dotfiles editor` 先同步编辑器配置，再恢复锁定插件、补齐工具，并更新 parser 到当前插件要求的版本。新增语言/插件或升级时使用 `dotfiles editor --update`，成功后会把新的 `lazy-lock.json` 记录回仓库；普通部署只读取插件锁。

用 `:LazyExtras` 增加语言后，先运行 `chezmoi add ~/.config/nvim/lazyvim.json` 记录选择，再执行 `dotfiles editor --update`。也可直接编辑仓库的 Lua 插件配置后执行该命令。继续使用 `:Lazy update` 时保留 LazyVim 原有的 parser 更新回调，完成后运行 `chezmoi add ~/.config/nvim/lazy-lock.json` 保存插件版本。Mason 包版本仍按其自身机制维护，`--update` 不强制重装已经存在的语言工具。

CLI 版本及 zsh 插件提交固定；LazyVim 插件由 `lazy-lock.json` 固定。Mason 包和 Treesitter parser 有各自的上游安装机制，不应将本仓库理解成整个系统的逐字节复现。字体、终端图像支持、Docker daemon 和项目依赖也不由它安装。

## 维护版本

```bash
# 修改 tools/catalog.json 后：
python3 scripts/generate-profiles.py
dotfiles lock
# 审查 tools/profiles/*/mise.toml 和 mise.lock 的差异

dotfiles tools
dotfiles doctor
```

`tools/catalog.json` 是 CLI 版本和档位的唯一手工清单。三个档位的清单由生成器输出，锁文件由固定版本的 mise 生成；锁文件包含 Linux x64 的下载地址和 SHA256。`scripts/bootstrap-versions.sh` 单独固定 chezmoi、mise 及它们的校验值。

安装使用 `mise install --locked`。锁文件不等于离线安装：缓存缺失时仍要下载。Linux ARM、macOS、原生 Windows 需要额外平台锁和安装适配，目前入口会尽早拒绝不支持的平台。

`dotfiles tools` 同步的范围是 mise 配置、mise 锁和本机选择；不会顺带覆盖其他 shell/编辑器配置。doctor 同时检查仓库清单与本机实际的 mise 配置，避免只确认“新版已下载”却仍选择旧版本。若更改了 apt 清单或需要应用整套仓库更新，运行 `bash install.sh`；它不会自动拉取或提交 Git 变更。

## 验证与结构

```bash
bash check.sh
# 不在 PATH 中时显式指定测试二进制：
CHEZMOI_TEST_BIN=/path/to/chezmoi bash check.sh
```

测试使用临时 HOME、假 sudo/apt 和测试密钥，不操作当前用户配置。CI 补充干净容器安装及重复运行。`check.sh` 检查生成清单、脚本语法、行为回归、所有档位/机器组合的模板、无密钥部署、重复 apply、ShellCheck（已安装时）。完整模板测试需要 chezmoi。

[Ubuntu 容器完整部署验证记录](docs/validation-2026-11-28.md) 包含真实 sudo 交互、断网使用、重复部署、发现的缺陷和覆盖边界。

```text
install.sh                     独立下载/克隆入口
scripts/dotfiles               分阶段命令入口
scripts/lib.sh                 代理、提权、校验下载
scripts/bootstrap-versions.sh  引导工具版本与 SHA256
scripts/generate-profiles.py   从版本清单生成档位
scripts/nvim-install.lua       编辑器依赖安装与结果验证
tools/catalog.json            工具与系统依赖清单
tools/profiles/*/              mise.toml、mise.lock、包列表
tools/zsh-plugins.lock         zsh 插件提交
dot_config/、dot_zshrc.tmpl     chezmoi 配置源
tests/                        隔离行为测试
```

当前支持标准 HOME 下的配置布局（`~/.config`），缓存/工具数据目录可遵循 XDG。Windows checkout 中的脚本通过 `.gitattributes` 固定为 LF，方便从 WSL 执行。
