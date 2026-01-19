# Simple Command Line Shell

Enhanced Python Shell — a lightweight, feature-rich command-line shell implemented in Python. This project provides a portable interactive shell with many common built-ins (ls, cd, cp, mv, rm, grep, alias, history, jobs, piping, redirection, tab-completion, etc.).

## Features

- Interactive prompt with colors and path shortening
- Command history and persistent history file
- Auto-completion for files and executables (uses `readline`/`pyreadline3` on Windows)
- Aliases persisted to `~/.pyshellrc`
- Background jobs, piping, redirection, wildcard expansion, and command substitution
- Built-in implementations for many common utilities (ls, grep, cp, mv, rm, chmod, mkdir, cat, etc.)
- Error logging to `errors.log`

## Requirements

- Python 3.8+
- On Windows, installing `pyreadline3` improves interactive editing and history handling.

Install dependencies (recommended inside a virtualenv):

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

If you prefer not to install dependencies, the shell will attempt to use the standard `readline` and will fall back gracefully in many cases.

## Quick Start

Run the shell directly:

```bash
python shell.py
```

Basic usage examples inside the shell:

- `ls -l` — list files
- `cd path` — change directory
- `history` — show command history
- `alias ll='ls -l'` — create an alias (persisted to `~/.pyshellrc` via `save_aliases`)
- `grep -n "pattern" file.txt` — search
- `sleep 5 &` — run background job

## Configuration

- Aliases are stored in `~/.pyshellrc` (the shell reads and writes this file).
- Command history is saved to `~/.pyshell_history` when the shell exits.
- Errors are appended to `errors.log` in the current working directory.

## Uploading to GitHub

Create a repository and push the project:

```bash
git init
git add .
git commit -m "Initial commit: add simple command line shell"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

Replace `<your-username>` and `<your-repo>` with your GitHub username and repository name.

## License

This project is licensed under the MIT License — see the included `LICENSE` file.

---

If you want, I can also add a `setup.py` or `pyproject.toml` for packaging, a CONTRIBUTING guide, or example config files. Let me know which you'd like next.