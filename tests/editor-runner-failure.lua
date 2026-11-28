-- Integration regression: run only in a disposable, fully installed dev HOME.
-- Expected exit code: 1. No repository contents are changed by this injection.
-- DOTFILES_INSTALL_EDITOR=1 DOTFILES_EDITOR_PHASE=plugins
-- DOTFILES_EDITOR_SCRIPT=/source/scripts/nvim-install.lua
-- nvim --headless -c 'lua dofile("/source/tests/editor-runner-failure.lua")'
local git = require("lazy.manage.git")
local original_info = git.info
local original_branch = git.get_branch
local target = require("lazy.core.config").plugins["lazy.nvim"].dir
local first = true
git.info = function(path, ...)
  local info = original_info(path, ...)
  if path == target and first then
    first = false
    info.commit = string.rep("0", 40)
  end
  return info
end
git.get_branch = function(plugin)
  if plugin.name == "lazy.nvim" then
    return nil
  end
  return original_branch(plugin)
end
dofile(assert(vim.env.DOTFILES_EDITOR_SCRIPT))
