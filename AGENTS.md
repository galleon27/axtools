Read and follow [CLAUDE.md](CLAUDE.md) in this folder; it holds all the project instructions.

## Git workflow (Antigravity)
- Always work directly in this local workspace folder (Local mode) so Houdini immediately loads updated HDAs and scripts.
- At the start of every new conversation, before creating or editing any files, create and check out a new descriptive `snake_case` Git branch from `main` (e.g., `git checkout -b <short_task_name> main`).
- Before switching branches, run `git status`. If there are uncommitted changes, ask the user before stashing, committing, or branching from the current state.
- If the conversation is read-only (questions/research only, no file edits), skip creating a branch.

