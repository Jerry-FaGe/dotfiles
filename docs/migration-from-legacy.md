# 从重构前版本迁移（2026-12-03）

适用于已经部署重构前版本（基线 `93f07bd3129356394c12edb79bc49dff888bd9ae`）的 Debian / Ubuntu x86_64 机器。使用新版 `dotfiles install` 做一次完整部署，之后再恢复日常 `chezmoi apply` 工作流。

目标是最终只使用新版工具链：新环境验收后，移出已经被替代的旧二进制、下载缓存和补全；项目 Node 环境迁完后再移出 fnm。备份只用于迁移期间回退，稳定后可以删除。密钥、凭据、本机配置和用户数据按实际用途保留。

旧机器不能只拉取仓库后运行 `chezmoi apply` / `chezmoi update`：旧 chezmoi 配置只有 `machine_type`，缺少新版模板需要的 `profile`、`secrets`。实测直接 apply 报 `map has no entry for key "profile"`；新版安装入口会先运行 `chezmoi init` 重新生成配置，再应用文件。

目标机器必须拿到完整的重构版本，包括根目录的 `dotfiles` 和 `scripts/deploy.sh`；旧的 `install.sh` 不再是安装入口。下面的更新步骤适用于已发布重构版的 `main`。本轮 WSL 实测在提交前使用了工作区快照，并记录 Git 基线和文件校验值；正式多机器部署使用已提交、发布的版本。

## 需要迁移什么

| 旧机器状态 | 新版行为 | 迁移处理 |
| --- | --- | --- |
| chezmoi `[data].machine_type` | 改用 `profile`、`secrets` | 完整安装时显式选档位；通常先选 `dev`，旧 `server` 机器类型不等于新版 `server` 档 |
| `~/.local/bin` 中的独立工具、系统 gh | 新工具由 mise 提供 | 验证替代路径和脚本后，按步骤 6 清理重复安装 |
| fnm 管理的 Node 和全局 npm 包 | 新 shell 不再初始化 fnm | 记录版本和全局包，在各项目目录执行 `mise install`，按需重装全局包，随后清理 fnm |
| 已有 age 身份和私密配置 | 没有新版 settings 时默认 `secrets=off` | 必须明确选择 `--age-key off` 或 `--age-key ~/.config/chezmoi/key.txt`；存在密钥不代表自动启用 |
| 旧代理字段 `PROXY_SERVER_IP` / `PROXY_PORT` | 新版只读取 `PROXY_URL` 或本机代理 URL 文件 | 手动明确当前机器应访问的 URL；仅重新导入密钥不会转换旧字段 |
| zinit 和插件 Git 目录 | 复用目录并检出锁定提交 | 未跟踪的缓存可保留；被跟踪文件有本地修改时安装失败，先保存并处理改动 |
| Neovim 配置、lazy-lock、LazyExtras | 同步受管配置，显式准备编辑器依赖 | 本地更新的锁文件和定制需要审查；保存配置及插件、Mason、parser 数据后再安装 |
| `local.zsh`、代理 URL 文件、gh 凭据、历史 | 不受新版同步覆盖 | 保留；检查 `local.zsh` 中是否还主动初始化 fnm 或把旧工具路径放到最前面 |
| 旧 chezmoi hooks 的执行记录 | 新版没有安装 hooks | 不需要清除 persistent state；保留它才能判断受管文件的本地修改 |

切到 `minimal` / `server` 不会卸载旧工具，也不会删除原有 Neovim 配置。它们是以后部署的档位选择，不是旧环境清理命令。

## 1. 留住当前会话并备份

先关闭正在写配置的 Neovim，保留一个可用的终端或 SSH 会话。以下示例在 **Bash** 中执行，使用默认 XDG 目录；自定义 XDG 路径、符号链接到其他位置的配置目录，应按真实路径备份，或使用文件系统快照。

先查看源仓库的本地改动，以及旧配置的目标差异。源仓库的修改要先保存并解决，不能用强制 reset 覆盖：

```bash
source=$(chezmoi source-path)
git -C "$source" status --short
chezmoi diff --exclude=scripts,encrypted
```

备份同时包含配置、原始源仓库、chezmoi 状态、旧二进制和会被更新的插件数据。归档含身份文件及凭据，应只留在本机受限目录，不要提交到仓库或贴进日志：

```bash
backup_umask=$(umask)
umask 077
backup=$(mktemp -d "$HOME/dotfiles-backup.XXXXXXXX")
printf '%s\n' "$source" > "$backup/source-path.txt"
git -C "$source" rev-parse HEAD > "$backup/source-commit.txt"
tar -C "$source" -czf "$backup/source.tar.gz" .

paths=(
  .zshrc .config .local/bin
  .local/share/zsh .local/share/zinit .local/share/nvim
  .local/share/mise .local/state/mise .cache/mise
  .local/state/nvim .cache/nvim .cache/zsh
  .local/share/fnm .cache/dotfiles
)
printf '%s\0' "${paths[@]}" > "$backup/targets.nul"
for path in "${paths[@]}"; do
  if [[ -e "$HOME/$path" || -L "$HOME/$path" ]]; then
    printf '%s\0' "$path"
  fi
done > "$backup/existing.nul"
tar -C "$HOME" --null -T "$backup/existing.nul" -czf "$backup/home.tar.gz"
umask "$backup_umask"
printf 'Backup: %s\n' "$backup"
```

另行记录 `fnm list`，以及各旧 Node 版本下的 `npm ls -g --depth=0`。新版不改动 fnm 目录，所以迁移期间先保留它。若曾用旧 `--one-shot` 安装而没有源仓库或 chezmoi 状态，先备份现有配置，再克隆新仓库；这类机器不能依赖旧 last-written 状态自动识别修改，需逐个审查文件冲突。

还要检查用户服务和应用配置中的 Node 绝对路径，例如 systemd `PATH`、后台服务的启动命令和子进程配置。仅迁移交互 shell 不能替代这些依赖。修改应用配置前另行备份，验证全局包及原生扩展，再重启受影响的服务并确认没有进程继续使用旧 Node。

## 2. 获取准备部署的重构版本并预览

在源仓库干净或本地修改已妥善处理后，切换到已经包含重构版的 `main`。使用 Fork 或其他发布分支时，替换为对应分支名：

```bash
git -C "$source" fetch origin
git -C "$source" switch main
git -C "$source" pull --ff-only
cd "$source"

bash ./dotfiles install --profile dev --age-key off --dry-run
chezmoi --source "$source" \
  --override-data '{"profile":"dev","secrets":"off"}' \
  diff --exclude=scripts,encrypted
```

第一条预览只列安装阶段；第二条临时提供新版模板数据，显示具体配置差异，不重新初始化本机配置。两条命令都已在旧配置状态上验证不改写 HOME。`config file template has changed` 的警告此时正常，真正安装时会重新初始化。

## 3. 明确代理与私密配置，再完整安装

推荐先选择以下两条路径中的一条。

**只使用公开配置，代理留在本机：** 将实际代理 URL 写入 `~/.config/dotfiles/proxy`（一行 URL、权限 `600`），通过 `--age-key off` 迁移。旧私钥和旧私密文件仍然保留，新的 shell 不加载旧私密文件。

```bash
bash ./dotfiles install --profile dev --age-key off
# 下载需要代理时，在同一条命令上加：
# --proxy-file "$HOME/.config/dotfiles/proxy"
```

代理服务在本机时使用 localhost；在其他机器时填实际可访问的主机地址。新版不会按旧字段猜测公网 IP 是否属于本机。`--proxy-file` 影响当前安装进程，日常 shell 中的 `proxy on` 则读取本机 URL 文件。

如果 curl 可以下载而 npm 一直失败，检查 `~/.npmrc` 的 `proxy` / `https-proxy` 是否写死了旧 WSL 网关。备份后移除失效的覆盖项，让 npm 使用当前代理环境；不要把认证配置或整个 `.npmrc` 一并删除。迁移全局包后还需实际运行命令和原生扩展；本轮 npm 提示安装脚本被跳过，按包名一次性允许并执行 `npm rebuild --global` 后才完成验证。

**继续使用 age 私密配置：** 显式提供已有身份。安装器会先验证它能解密仓库密文，再使用它：

```bash
bash ./dotfiles install --profile dev \
  --age-key "$HOME/.config/chezmoi/key.txt"
```

如果密文内容仍是旧代理字段，安装可以成功，但 `proxy on` 尚不可用。通过 `chezmoi edit ~/.config/zsh/proxy.private.zsh` 将内容改为当前机器需要的 `PROXY_URL='http://HOST:PORT'`，再运行 `chezmoi apply`。这会修改源仓库的密文；若不同机器需要不同 URL，优先使用各自的本机代理文件。

基础依赖已齐备、希望保持当前登录 shell 时可以追加 `--user-only`。首次迁移需要完整安装；单独 `install config` 只转换配置，不会准备 mise 工具、插件和编辑器。

## 4. 处理冲突和失败

不要为了越过冲突添加 `chezmoi --force` 或删除 chezmoi 状态。交互安装允许审查冲突；`--non-interactive` 在有冲突时返回失败，并保留冲突文件。应用过程不是事务：失败前可能已写入其他无冲突文件，完整部署也可能继续执行独立阶段。

- **`.zshrc` / Zsh 模块有本机定制：** 对照备份，把需要保留的 alias、函数、环境变量整理到 `~/.config/zsh/local.zsh`，再审查应用新版受管文件。
- **`lazy-lock.json` / `lazyvim.json` 有修改：** 确认是否来自 `:Lazy update` 或 `:LazyExtras`。决定保留的定制应合入源仓库；若选择仓库锁定版本，先保留旧文件，再接受新版。`dotfiles update editor` 会更新仓库锁，不应拿它作为迁移的默认步骤。
- **zinit 报 `Plugin contains local changes`：** 用错误中给出的目录执行 `git status` / `git diff`，保存改动后处理。不要对整个插件目录自动 `reset --hard`。
- **下载或编译失败：** 根据阶段错误修复网络、系统依赖后重跑同一条完整安装命令。已有 lazy.nvim 部分克隆仍可能需要补下载对象；本次迁移不会自动转换旧克隆格式。

## 5. 验收替代环境

完整安装返回成功后，在一个新开的登录会话中执行：

```zsh
dotfiles doctor
whence -p mise fzf rg node nvim
mise which node
mise which nvim
proxy status
```

确认工具来自 mise shims 或版本目录；再进入有 `.nvmrc` / `.node-version` 的项目，执行 `mise install` 并验证 `node --version`、`npm --version`。实际打开 Neovim，检查日常语言的 LSP、格式化、补全和语法高亮。

`doctor` 检查当前选定档位及 shell 启动，不代表每个项目、旧 Node 全局包或所有编辑器功能都已经迁移。新 shell 还可能继承旧进程导出的 `FNM_*`、代理或 GitHub token；重新登录后再验证，检查本机启动文件是否重复初始化旧工具。

cron、systemd、非交互 SSH 和 Bash 脚本不一定加载 Zsh 配置。对于依赖受管版本的命令，可用 `~/.local/bin/mise exec -- <命令>`；直接写死 `~/.local/bin/node` / `nvim` 等旧路径的脚本需要单独修改。旧独立二进制暂存不会阻碍已验证的交互 shell，但硬编码路径仍可能运行它们。

## 6. 清理已经被替代的内容

以下脚本是一次性迁移工具，独立于日常安装。先预览具体路径，再执行；执行时会先要求 `dotfiles doctor` 通过，将旧文件移到权限 `700` 的 `~/.local/state/dotfiles/retired-legacy-*` 目录，并记录清单。原位置不再保留旧工具，方便发现仍依赖旧路径的脚本。安装失败时不执行清理。

```bash
python3 scripts/retire-legacy.py
python3 scripts/retire-legacy.py --apply
```

处理范围：

| 内容 | 默认处理 |
| --- | --- |
| 旧安装器写入 `~/.local/bin` 的 fzf、age/age-keygen、nvim、eza、bat、fd、rg、yazi/ya、lazygit、lazydocker、fastfetch、tldr、starship、uv/uvx、zoxide | 仅当 `mise which` 找到当前启用、可执行且位于 mise 安装目录内的独立替代文件时移出 |
| 旧版按软件版本命名的 `~/.cache/dotfiles/downloads` 归档 | 移出；保留新版以 SHA256 命名的缓存 |
| `~/.cache/zsh/uv-completion.zsh`、`uvx-completion.zsh` | 移出；新版部署时生成正式补全 |
| fnm 二进制、版本和全局包目录、`_fnm` 补全 | 默认保留；完成项目迁移后用下方选项清理 |
| chezmoi、mise、dotfiles、mise shims、清单以外的脚本或符号链接 | 保留；脚本只处理旧安装器的明确名称，符号链接由用户按实际用途处理 |
| gh 登录信息、age 私钥、代理配置、local.zsh、历史、项目文件、Mason 数据 | 保留，不属于重复工具安装 |

脚本无法判断同名文件后来是否被你改成了自定义包装器，所以必须审查预览；所有移出的文件都可从临时备份恢复。`minimal` / `server` 档缺少的工具不会被当作“已有替代品”清理；不再需要的额外工具可另行卸载。

已经将需要的 Node 版本、全局 npm 包和本机 shell 初始化迁到 mise 后：

```bash
python3 scripts/retire-legacy.py --retire-fnm
python3 scripts/retire-legacy.py --retire-fnm --apply
```

此选项要求 mise 提供 Node 和 npm，额外移出默认 `~/.local/share/fnm`、`~/.local/bin/fnm` 和 `_fnm`。它不代表项目兼容性自动验证通过。自定义 `FNM_DIR` 会停止清理，需要按真实位置处理；打开新登录会话可消除旧 fnm multishell 的环境残留。

**系统 gh 和 apt 源：** 它们属于系统级安装，另行审查。确认 `mise which gh` 和 `gh auth status` 正常，其他账户及系统脚本也不再依赖 `/usr/bin/gh` 后，先预览，再卸载包：

```bash
sudo apt-get -s remove gh
sudo apt-get remove gh
```

旧仓库实际创建的源文件是 `/etc/apt/sources.list.d/github-cli.list`，密钥是 `/etc/apt/keyrings/githubcli-archive-keyring.gpg`。确认这些文件仍只用于这个源后，可保存到迁移备份并从 apt 目录移出，再运行 `sudo apt-get update`。无需顺带执行 `autoremove`，也无需删除 `~/.config/gh`；回退系统 gh 时恢复该源并重新安装包。

**不再使用的插件状态：** zinit、lazy.nvim、Mason 和 Treesitter 都继续使用，不需要整体删除重装。出现旧部分克隆损坏或不可复用的生成文件时，可先保存对应目录的定制，再把报错的单个插件目录移出，运行 `dotfiles install plugins` / `dotfiles install editor` 重新生成。

清理结束后重新登录，执行 `dotfiles doctor` 和实际项目检查。确认无需回退后，可以删除本次 `retired-legacy-*` 和 `dotfiles-backup.*` 的**具体目录**释放空间；它们不需要长期保存。

## 回退

在保留的 Bash 会话中操作，先关闭新启动的编辑器。将 `backup` 指向步骤 1 输出的目录。以下方法保留迁移后的数据，再恢复备份，适用于上面的默认目录布局：

```bash
backup="$HOME/dotfiles-backup.实际后缀"
source=$(cat "$backup/source-path.txt")
mkdir -p "$backup/after-migration"
while IFS= read -r -d '' path; do
  if [[ -e "$HOME/$path" || -L "$HOME/$path" ]]; then
    mkdir -p "$backup/after-migration/$(dirname "$path")"
    mv -- "$HOME/$path" "$backup/after-migration/$path"
  fi
done < "$backup/targets.nul"
tar -C "$HOME" -xzf "$backup/home.tar.gz"

mv -- "$source" "$backup/after-migration-source"
mkdir -p "$source"
tar -C "$source" -xzf "$backup/source.tar.gz"
```

该回退包含配置、chezmoi last-written 状态和用户工具/插件，不卸载新增 apt 包，也不修改账户登录 shell。若登录 shell 原先不是 Zsh 且迁移时改变过它，需要单独恢复。回退后从新会话验证旧环境；迁移期间新产生的配置和编辑器状态仍在 `after-migration` 中，可按需找回。

## 可重复验证

`tests/test_legacy_migration.py` 对真实旧源树执行 init 和配置 apply，排除旧安装 hooks；使用临时 HOME、临时生成的 age 身份/密文和本地 Git 插件远端。它不读取真实私钥，不重新执行旧版清理脚本。

```bash
legacy=$(mktemp -d)
git archive 93f07bd3129356394c12edb79bc49dff888bd9ae | tar -x -C "$legacy"
DOTFILES_LEGACY_SOURCE="$legacy" \
  CHEZMOI_TEST_BIN="$(command -v chezmoi)" \
  python3 -m unittest discover -s tests -p test_legacy_migration.py -v
```

需要 Bash、Zsh、Git、Python 3、chezmoi、age 和 age-keygen。未提供旧源树或必要工具时，这组测试明确跳过；普通 `check.sh` 不会因此联网下载历史版本。已有持续集成的浅克隆可能不含该提交，需先获取历史。

隔离测试结果见 [旧环境迁移验证记录](validation-migration-2026-12-03.md)，日常 WSL 的实际迁移见 [真实 WSL 迁移记录](validation-wsl-migration-2026-12-03.md)。
