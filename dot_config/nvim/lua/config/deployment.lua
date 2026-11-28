-- Normal editing uses installed dependencies. dotfiles editor performs downloads.
return {
  {
    "mason-org/mason.nvim",
    build = false,
    opts = {
      registry_cache = { refresh = vim.env.DOTFILES_INSTALL_EDITOR == "1" },
    },
    config = function(_, opts)
      require("mason").setup(opts)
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
  {
    "nvim-treesitter/nvim-treesitter",
    build = false,
    opts = function(_, opts)
      opts.dotfiles_parsers = opts.ensure_installed or {}
      opts.ensure_installed = {}
    end,
  },
}
