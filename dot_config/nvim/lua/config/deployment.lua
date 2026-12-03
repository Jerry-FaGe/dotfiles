-- Normal editing uses installed dependencies. dotfiles install editor performs downloads.
local treesitter = {
  "nvim-treesitter/nvim-treesitter",
  opts = function(_, opts)
    opts.dotfiles_parsers = opts.ensure_installed or {}
    opts.ensure_installed = {}
  end,
}
-- Provisioning waits for parsers in a separate phase. Interactive :Lazy updates
-- keep LazyVim's original parser update hook.
if vim.env.DOTFILES_INSTALL_EDITOR == "1" then
  treesitter.build = false
end

return {
  {
    "mason-org/mason.nvim",
    build = false,
    opts = {
      registry_cache = { refresh = vim.env.DOTFILES_INSTALL_EDITOR == "1" },
    },
    config = function(_, opts)
      require("mason").setup(opts)
      require("mason-registry"):on("package:install:success", function()
        vim.defer_fn(function()
          require("lazy.core.handler.event").trigger({
            event = "FileType",
            buf = vim.api.nvim_get_current_buf(),
          })
        end, 100)
      end)
    end,
  },
  {
    "neovim/nvim-lspconfig",
    opts = function(_, opts)
      opts.dotfiles_mason_servers = {}
      for name, server in pairs(opts.servers or {}) do
        if name ~= "*" and server ~= false then
          server = server == true and {} or server
          if server.enabled ~= false and server.mason ~= false then
            table.insert(opts.dotfiles_mason_servers, name)
          end
          server.mason = false
          opts.servers[name] = server
        end
      end
    end,
  },
  {
    "mason-org/mason-lspconfig.nvim",
    opts = function(_, opts)
      opts.dotfiles_mason_servers = opts.ensure_installed or {}
      opts.ensure_installed = {}
    end,
  },
  treesitter,
}
