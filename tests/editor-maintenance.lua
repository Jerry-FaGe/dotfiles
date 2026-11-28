-- Run in an isolated, installed dev HOME without DOTFILES_INSTALL_EDITOR.
-- Verify normal loading stays offline and explicit Mason installs can activate LSPs.
local ok, err = xpcall(function()
  local lazy = require("lazy")
  local config = require("lazy.core.config")
  assert(type(config.plugins["nvim-treesitter"].build) == "function", "Missing interactive parser update hook")
  local registry = require("mason-registry")
  registry.refresh = function()
    error("Normal editor loading must not refresh the registry")
  end
  lazy.load({ plugins = { "mason.nvim" } })
  local event = require("lazy.core.handler.event")
  local triggered = false
  event.trigger = function(args)
    if args.event == "FileType" then
      triggered = true
    end
  end
  registry:emit("package:install:success")
  assert(vim.wait(1000, function() return triggered end), "Mason install did not trigger FileType")
  assert(vim.v.errmsg == "", vim.v.errmsg)
  print("Verified offline loading, parser update hook, and Mason FileType callback")
end, debug.traceback)
if not ok then
  vim.api.nvim_err_writeln(tostring(err))
  vim.cmd("cquit 1")
else
  vim.cmd("qa!")
end
