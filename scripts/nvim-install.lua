-- Executed by dotfiles install editor in a fresh Neovim process for each phase.
-- Neovim can exit zero after a failed :command; explicitly fail on any error here.
local function options(name)
  local plugin = assert(require("lazy.core.config").plugins[name], "Missing plugin: " .. name)
  return require("lazy.core.plugin").values(plugin, "opts", false)
end

local function wait_for_runner(runner)
  -- Runner errors need not appear as task failures, so check both channels.
  local runner_error
  runner._running:on("error", function(err)
    runner_error = err
  end)
  runner:wait()
  assert(not runner_error, tostring(runner_error))
end

local function provision()
  assert(vim.v.errmsg == "", vim.v.errmsg)
  local lazy = require("lazy")
  local phase = vim.env.DOTFILES_EDITOR_PHASE
  if phase == "plugins" then
    local config = require("lazy.core.config")
    local lock = vim.json.decode(table.concat(vim.fn.readfile(config.options.lockfile), "\n"))
    local git = require("lazy.manage.git")
    local restore = {}
    if vim.env.DOTFILES_UPDATE_EDITOR == "1" then
      wait_for_runner(require("lazy.manage").update({ wait = false, show = false }))
      lock = vim.json.decode(table.concat(vim.fn.readfile(config.options.lockfile), "\n"))
    else
      for name, plugin in pairs(config.plugins) do
        if not plugin._.is_local then
          assert(lock[name], "Plugin is not pinned: " .. name .. ". Run: dotfiles update editor")
          local head = git.info(plugin.dir)
          if not head or head.commit ~= lock[name].commit then
            table.insert(restore, name)
          end
        end
      end
      if #restore > 0 then
        wait_for_runner(require("lazy.manage").restore({ wait = false, show = false, plugins = restore }))
      end
    end
    local verified = 0
    for name, plugin in pairs(config.plugins) do
      assert(plugin._.installed, "Plugin not installed: " .. name)
      for _, task in ipairs(plugin._.tasks or {}) do
        assert(not task:running(), "Plugin task still running: " .. name)
        assert(not task:has_errors(), "Plugin task failed: " .. name .. "\n" .. task:output())
      end
      if not plugin._.is_local then
        assert(lock[name], "Plugin is not pinned: " .. name)
        assert(git.info(plugin.dir).commit == lock[name].commit, "Plugin differs from lock: " .. name)
        verified = verified + 1
      end
    end
    print("Verified " .. verified .. " pinned Neovim plugins")
  elseif phase == "mason" then
    lazy.load({ plugins = { "mason.nvim", "mason-lspconfig.nvim" } })
    assert(vim.fn.exists(":MasonInstall") == 2, "Mason did not load")
    local registry = require("mason-registry")
    registry.refresh()
    local packages = {}
    for _, name in ipairs(options("mason.nvim").ensure_installed or {}) do
      packages[name] = true
    end
    local mapping = require("mason-lspconfig.mappings").get_mason_map().lspconfig_to_package
    for _, plugin in ipairs({ "nvim-lspconfig", "mason-lspconfig.nvim" }) do
      for _, server in ipairs(options(plugin).dotfiles_mason_servers or {}) do
        if mapping[server] then
          packages[mapping[server]] = true
        end
      end
    end
    local missing = {}
    for name in pairs(packages) do
      if not registry.get_package(name):is_installed() then
        table.insert(missing, name)
      end
    end
    table.sort(missing)
    if #missing > 0 then
      -- Mason's headless command blocks until completion and cquits on failure.
      print("Installing Mason packages: " .. table.concat(missing, ", "))
      -- Avoid interpreting npm's stderr warnings as Vim command exceptions.
      require("mason.api.command").MasonInstall(missing, { quiet = true })
    end
    for name in pairs(packages) do
      assert(registry.get_package(name):is_installed(), "Mason package missing: " .. name)
    end
    print("Verified " .. vim.tbl_count(packages) .. " Mason packages")
  elseif phase == "parsers" then
    lazy.load({ plugins = { "nvim-treesitter" } })
    local ts = require("nvim-treesitter")
    local requested = options("nvim-treesitter").dotfiles_parsers
    assert(type(requested) == "table" and #requested > 0, "No configured parsers")
    local unique = {}
    for _, parser in ipairs(requested) do
      unique[parser] = true
    end
    local parsers = vim.tbl_keys(unique)
    table.sort(parsers)
    assert(ts.install(parsers, { max_jobs = 4, summary = true }):wait(840000), "Parser installation failed")
    -- Older/manual installs can have a parser without its revision metadata.
    -- Rebuild these once before update, whose version check requires that file.
    local ts_config = require("nvim-treesitter.config")
    local definitions = require("nvim-treesitter.parsers")
    local repair = {}
    for _, parser in ipairs(ts_config.norm_languages(parsers, { unsupported = true })) do
      local info = definitions[parser] and definitions[parser].install_info
      local revision_file = ts_config.get_install_dir("parser-info") .. "/" .. parser .. ".revision"
      if info and info.revision and vim.fn.filereadable(revision_file) == 0 then
        table.insert(repair, parser)
      end
    end
    if #repair > 0 then
      assert(ts.install(repair, { force = true, max_jobs = 4, summary = true }):wait(840000), "Parser repair failed")
    end
    assert(ts.update(parsers, { max_jobs = 4, summary = true }):wait(840000), "Parser update failed")
    local installed = ts.get_installed("parsers")
    for _, parser in ipairs(parsers) do
      assert(vim.tbl_contains(installed, parser), "Parser missing: " .. parser)
    end
    print("Verified configured parsers (" .. #installed .. " installed languages)")
  else
    error("Unknown editor phase: " .. tostring(phase))
  end
  assert(vim.v.errmsg == "", vim.v.errmsg)
end

local ok, err = xpcall(provision, debug.traceback)
if not ok then
  vim.api.nvim_err_writeln(tostring(err))
  vim.cmd("cquit 1")
else
  vim.cmd("qa!")
end
