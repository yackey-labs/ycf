# CLAUDE.md — ycf

## What This Is

`ycf` (Yackey Cloud Forgejo) is a purpose-built CLI for the Forgejo instance at `forgejo.yackey.cloud`. It provides typed, ergonomic access to all 473 Forgejo API endpoints as structured subcommands, generated from the Forgejo OpenAPI spec.

## Project Structure

```
ycf/
├── Cargo.toml              # Workspace root
├── swagger.v1.json         # Forgejo OpenAPI spec (source of truth)
├── codegen/
│   └── generate.py         # Code generator: spec → Rust
└── crates/
    ├── ycf-client/          # HTTP client + generated API methods + models
    │   └── src/
    │       ├── lib.rs
    │       ├── client.rs    # ForejoClient with auth + base URL
    │       ├── models/      # Generated request/response structs
    │       └── api/         # Generated API method impls (one file per tag)
    └── ycf/                 # CLI binary
        └── src/
            ├── main.rs
            ├── commands/    # Generated clap subcommands (one file per tag)
            └── output.rs    # Shared output formatting helpers
```

## Key Commands

| Command | Purpose |
|---------|---------|
| `cargo build --workspace` | Build everything |
| `cargo clippy --workspace` | Lint check |
| `./install.sh` | Build and install `ycf` binary to `~/.cargo/bin` |
| `python3 codegen/generate.py` | Regenerate models, API methods, and commands from spec |

**Important:** After building or making changes, always run `./install.sh` to keep the locally installed `ycf` binary up to date.

## Codegen Approach

The generator (`codegen/generate.py`) reads `swagger.v1.json` and produces:

1. **Models** (`ycf-client/src/models/`) — Rust structs with serde for every schema
2. **API methods** (`ycf-client/src/api/`) — Typed methods on `ForgejoClient`, one file per API tag
3. **CLI commands** (`ycf/src/commands/`) — Clap subcommands that parse args and call API methods

Generated files have an `// Auto-generated` header comment. You can edit generated files (e.g., to improve output formatting in `commands/`), but re-running the generator will overwrite them.

## Adding New Endpoints

1. Update `swagger.v1.json` with the new/changed spec
2. Run `python3 codegen/generate.py`
3. Build: `cargo build --workspace`
4. Install: `./install.sh`
5. Optionally polish the generated command output in `crates/ycf/src/commands/`

## Authentication

```bash
ycf auth login --token <YOUR_FORGEJO_API_TOKEN>
ycf auth status
```

Config is stored at `~/.config/ycf/config.toml`. The `YCF_TOKEN` environment variable overrides the stored token.

## CI

Forgejo Actions CI runs on push to `main` and on PRs: builds the workspace and runs clippy with `-D warnings`.
# ycf
