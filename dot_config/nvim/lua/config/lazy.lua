-- Lazy.nvim 是 LazyVim 的插件管理器。
-- 官方 starter 就是通过这个文件引导整个插件系统启动。

local lazypath = vim.fn.stdpath("data") .. "/lazy/lazy.nvim"
if not (vim.uv or vim.loop).fs_stat(lazypath) then
  if vim.env.DOTFILES_INSTALL_EDITOR ~= "1" then
    vim.schedule(function()
      vim.notify("Editor plugins are not installed. Run: dotfiles install editor", vim.log.levels.WARN)
    end)
    return
  end
  local lock = vim.json.decode(table.concat(vim.fn.readfile(vim.fn.stdpath("config") .. "/lazy-lock.json"), "\n"))
  local revision = assert(lock["lazy.nvim"], "lazy.nvim is missing from lazy-lock.json").commit
  local temporary = lazypath .. ".installing"
  vim.fn.delete(temporary, "rf")
  for _, command in ipairs({
    { "git", "init", "--quiet", temporary },
    { "git", "-C", temporary, "fetch", "--depth=1", "https://github.com/folke/lazy.nvim.git", revision },
    { "git", "-C", temporary, "checkout", "--quiet", "--detach", "FETCH_HEAD" },
    { "git", "-C", temporary, "remote", "add", "origin", "https://github.com/folke/lazy.nvim.git" },
  }) do
    local out = vim.fn.system(command)
    if vim.v.shell_error ~= 0 then
      vim.api.nvim_err_writeln("Failed to bootstrap lazy.nvim: " .. out)
      vim.fn.delete(temporary, "rf")
      vim.cmd("cquit 1")
      return
    end
  end
  assert(vim.uv.fs_rename(temporary, lazypath))
end
vim.opt.rtp:prepend(lazypath)

if vim.env.DOTFILES_INSTALL_EDITOR == "1" and vim.env.DOTFILES_UPDATE_EDITOR ~= "1" then
  -- lazy installs in multiple discovery rounds. Its lock update can discard
  -- pins for plugins not discovered yet; provisioning must only read the lock.
  require("lazy.manage.lock").update = function() end
end

require("lazy").setup({
  -- Bound parallel downloads on proxied connections. Fetch complete objects so
  -- checking out a lockfile commit cannot fail halfway through on a lazy fetch.
  concurrency = 4,
  git = { filter = false },

  spec = {
    -- The bootstrap checks out a commit directly, so declare the default branch
    -- explicitly for lazy's later restore/update operations.
    { "folke/lazy.nvim", branch = "main" },
    -- 1. LazyVim 官方主配置（必须最先加载）。
    { "LazyVim/LazyVim", import = "lazyvim.plugins" },

    -- 2. LazyVim 官方 extras（必须在 plugins 之前）。
    { import = "lazyvim.plugins.extras.lang.json" },
    { import = "lazyvim.plugins.extras.lang.toml" },
    { import = "lazyvim.plugins.extras.lang.yaml" },
    { import = "lazyvim.plugins.extras.lang.typescript" },
    { import = "lazyvim.plugins.extras.lang.tailwind" },
    { import = "lazyvim.plugins.extras.lang.python" },
    { import = "lazyvim.plugins.extras.lang.docker" },
    { import = "lazyvim.plugins.extras.linting.eslint" },
    { import = "lazyvim.plugins.extras.editor.inc-rename" },

    -- 3. 本地自定义插件和覆写（最后加载）。
    { import = "plugins" },
    -- Keep downloads in the explicit provisioning command, after all user options.
    { import = "config.deployment" },
  },
  defaults = {
    -- 自定义插件默认在启动时加载。
    -- 这样配置更直观，也更适合刚开始维护 LazyVim 的阶段。
    lazy = false,

    -- LazyVim 官方建议保留 false。
    -- 许多插件虽然声明了 release 版本，但实际常常比主分支更旧，容易出兼容问题。
    version = false,
  },

  -- 首次安装时先确保至少能进一个有配色的界面。
  install = { missing = vim.env.DOTFILES_INSTALL_EDITOR == "1", colorscheme = { "tokyonight", "habamax" } },

  checker = {
    enabled = false,

    -- 不在启动时弹通知，避免把编辑器变成消息中心。
    notify = false,
  },

  performance = {
    rtp = {
      -- 关闭一些基本用不到的内置插件，减少启动负担。
      disabled_plugins = {
        "gzip",
        "tarPlugin",
        "tohtml",
        "tutor",
        "zipPlugin",
      },
    },
  },
})
