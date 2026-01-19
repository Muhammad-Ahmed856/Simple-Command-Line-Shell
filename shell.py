'''#!/usr/bin/env python3'''
"""
Enhanced Python Shell
A feature-rich shell implementation with advanced functionality
"""

import os
import subprocess
import shlex # shlex used for command parsing
import time
import glob # glob used for wildcard expansion
import re # re used for grep and env var expansion
import signal
import sys
import shutil # shutil used by several built-ins (cp, mv, rm)
import platform
import datetime
import calendar
import stat
import getpass

# ---------------- Detect Git Bash / WSL on Windows ----------------
GIT_BASH_PATHS = [
    r"C:\Program Files\Git\bin\bash.exe",
    r"C:\Program Files (x86)\Git\bin\bash.exe",
]
GIT_BASH = None
WSL_AVAILABLE = False

def detect_git_bash():
    global GIT_BASH
    for p in GIT_BASH_PATHS:
        if os.path.exists(p):
            GIT_BASH = p
            return p
    gitbash = shutil.which('bash')
    if gitbash:
        low = gitbash.lower()
        if 'git' in low or 'msys' in low or 'mingw' in low:
            GIT_BASH = gitbash
            return gitbash
    return None

def detect_wsl():
    return shutil.which('wsl') is not None

if os.name == 'nt':
    detect_git_bash()
    WSL_AVAILABLE = detect_wsl()

# ---------- COLORS ----------
BLUE = "\033[34m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
CYAN = "\033[36m"
RESET = "\033[0m"

# ---------- AUTO-COMPLETE ----------
try:
    import readline
except ImportError:
    if os.name == 'nt':
        os.system("pip install pyreadline3")
    else:
        os.system("pip install readline")
    try:
        import readline
    except ImportError:
        readline = None

if readline:
    def completer(text, state):
        if not text:
            options = os.listdir(".")
        else:
            dirname = os.path.dirname(text) or "."
            partial = os.path.basename(text)
            try:
                files = os.listdir(dirname)
            except Exception:
                files = []
            options = []
            for f in files:
                if f.startswith(partial):
                    if dirname == ".":
                        options.append(f)
                    else:
                        options.append(f"{dirname}/{f}")
        
        # Add commands from PATH
        for path in os.environ["PATH"].split(os.pathsep):
            if os.path.isdir(path):
                try:
                    for f in os.listdir(path):
                        if f.startswith(text) and os.access(os.path.join(path, f), os.X_OK):
                            options.append(f)
                except (PermissionError, FileNotFoundError):
                    continue
        
        options = list(dict.fromkeys(options))
        if state < len(options):
            return options[state]
        return None

    readline.set_completer(completer)
    readline.parse_and_bind("tab: complete")
    readline.set_history_length(1000)

# ---------- GLOBALS ----------
command_history = []
jobs = {}  # job_id: {'process': subprocess.Popen, 'command': str}
job_counter = 1
HISTORY_FILE = os.path.expanduser("~/.pyshell_history")

# ---------- ERROR LOGGING ----------
def log_error(msg):
    """Log errors to file"""
    with open("errors.log", "a") as f:
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        f.write(f"[{timestamp}] {msg}\n")

# ---------- SAFETY FUNCTIONS ----------
def is_safe_path(path):
    """Prevent directory traversal attacks"""
    try:
        base_dir = os.getcwd()
        requested_path = os.path.abspath(os.path.join(base_dir, path))
        return requested_path.startswith(base_dir)
    except Exception:
        return False


# ---------- CONFIGURATION ----------
CONFIG_FILE = os.path.expanduser("~/.pyshellrc")
aliases = {}


def load_aliases():
    """Load aliases from CONFIG_FILE. Supports lines like:
    alias ll='ls -l'
    """
    global aliases
    aliases = {}
    try:
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                for raw in f:
                    line = raw.strip()
                    if not line or line.startswith('#'):
                        continue
                    # support lines like: alias name='cmd' or alias name="cmd" or alias name=cmd
                    if line.startswith('alias '):
                        try:
                            _, rest = line.split(' ', 1)
                            name, val = rest.split('=', 1)
                            name = name.strip()
                            val = val.strip()
                            if (val.startswith("'") and val.endswith("'")) or (val.startswith('"') and val.endswith('"')):
                                val = val[1:-1]
                            aliases[name] = val
                        except ValueError:
                            continue
    except Exception:
        # Don't fail startup if config can't be read
        pass


def save_aliases():
    """Persist aliases to CONFIG_FILE as alias lines."""
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            for name, val in aliases.items():
                # Write in a way that's also usable by other shells
                safe_val = val.replace("'", "'\\''")
                f.write(f"alias {name}='{safe_val}'\n")
    except Exception:
        # Best-effort; do not raise on save failures
        pass

# ---------- HISTORY MANAGEMENT ----------
def load_history():
    """Load command history from file"""
    if readline and os.path.exists(HISTORY_FILE):
        try:
            readline.read_history_file(HISTORY_FILE)
        except Exception:
            pass

def save_history():
    """Save command history to file"""
    if readline:
        try:
            readline.write_history_file(HISTORY_FILE)
        except Exception:
            pass

# ---------- HELP MENU ----------
def show_help():
    """Display comprehensive help menu"""
    print(YELLOW + "Enhanced Python Shell - Supported Commands" + RESET)
    print("""
Built-in Commands:
    cd <dir>        Change directory
    pwd             Print working directory
    clear           Clear the screen
    exit/quit       Exit shell
    history         Show command history
    help            Show this help    
    jobs            List background jobs
    fg <job_id>     Bring job to foreground
    kill <job_id>   Kill background job
    export          Set environment variable: export VAR=value
    echo [text]     Print text to the screen
    touch <file> [...]  Create file(s) or update modification time
    nano <file>       Edit file with $EDITOR or fallback editor (nano/vi/notepad)
    ls [-l] [-a] [dir]  List files (supports -l for details, -a for all files)
    uname [-a|-s|-n|-r|-v|-m|-p|-o]  Print system information (like GNU uname)
    uptime               Show how long the system has been running
    date                 Show or format the current date and time
    cal [month] [year]    Print calendar for month/year; 'cal 2025' prints whole year; 'cal -y 2025' prints year
    alias [name[='cmd']]  Define or show aliases (persisted to ~/.pyshellrc)
    grep [-r] [-i] [-n] [-l] PATTERN [FILE...]  Search for PATTERN in files (regex)
    chmod [-R] [-v] MODE FILE...  Change file permission bits (numeric or symbolic)
    unalias <name>        Remove an alias
    cat <file> [...]  Print file contents
    cp [-r] <src> <dest>   Copy files or directories (use -r for dirs)
    mv <src> <dest>        Move/rename files or directories
    rm [-r] [-f] <file>    Remove files or directories (-f to ignore errors)
    mkdir [-p] <dir>       Create directory (use -p to create parents)

Shell Features:
    Arrow keys      Navigate history
    Auto-complete   Commands & files
    Piping          command1 | command2
    Redirection     > >> < 2>
    Background      Add & to run command in background
    Multi-command   Separate commands with ;
    Command substitution $(cmd)
    Wildcards       *.txt, file?.py
    Timing          time <cmd>
    Environment     $VAR expansion
    Error logging   errors.log
""")

# ---------- PROMPT ----------
def get_prompt():
    """Generate colorful prompt"""
    username = os.getenv("USERNAME") or os.getenv("USER") or "user"
    hostname = os.getenv("HOSTNAME") or "localhost"
    try:
        cwd = os.getcwd()
        home = os.path.expanduser("~")
        if cwd.startswith(home):
            cwd = "~" + cwd[len(home):]
    except Exception:
        cwd = "?"
    
    return f"{BLUE}{username}{RESET}@{CYAN}{hostname}{RESET}:{GREEN}{cwd}{RESET}$ "

# ---------- UTILS ----------
def expand_aliases(cmd):
    """Expand command aliases"""
    # Expand first token if it matches a defined alias
    try:
        parts = shlex.split(cmd)
    except Exception:
        return cmd

    if not parts:
        return cmd

    first = parts[0]
    if first in aliases:
        alias_val = aliases[first]
        # If alias expands to multiple tokens, merge them with the rest
        try:
            alias_parts = shlex.split(alias_val)
        except Exception:
            alias_parts = alias_val.split()
        new_parts = alias_parts + parts[1:]
        # Reconstruct command preserving spacing around arguments
        return ' '.join(shlex.quote(p) for p in new_parts)
    return cmd

def expand_wildcards(args):
    """Expand wildcards in arguments"""
    expanded = []
    for arg in args:
        if '*' in arg or '?' in arg or '[' in arg:
            matches = glob.glob(arg)
            if matches:
                expanded.extend(matches)
            else:
                expanded.append(arg)
        else:
            expanded.append(arg)
    return expanded

def expand_env_vars(cmd):
    """Expand environment variables in command"""
    def replace_var(match):
        var_name = match.group(1) or match.group(2)
        return os.getenv(var_name, match.group(0))
    
    cmd = re.sub(r'\$(\w+)|\$\{(\w+)\}', replace_var, cmd)
    return cmd

def command_substitution(cmd):
    """Handle command substitution $(cmd)"""
    pattern = r'\$\((.*?)\)'
    while re.search(pattern, cmd):
        for match in re.findall(pattern, cmd):
            try:
                output = subprocess.check_output(
                    match, shell=True, text=True, stderr=subprocess.DEVNULL
                ).strip()
            except Exception:
                output = ""
            cmd = cmd.replace(f"$({match})", output)
    return cmd


def get_uptime_seconds():
    """Return system uptime in seconds where possible, otherwise None."""
    # Linux: /proc/uptime
    if os.name != 'nt':
        try:
            with open('/proc/uptime', 'r') as f:
                parts = f.read().split()
                if parts:
                    return int(float(parts[0]))
        except Exception:
            # Fall back to parsing `uptime -p` if available
            try:
                out = subprocess.check_output(['uptime', '-p'], text=True).strip()
                # Out example: 'up 1 hour, 2 minutes'
                out = out.replace('up ', '')
                seconds = 0
                for piece in out.split(','):
                    piece = piece.strip()
                    m = re.match(r"(\d+)\s+day", piece)
                    if m:
                        seconds += int(m.group(1)) * 86400
                        continue
                    m = re.match(r"(\d+)\s+hour", piece)
                    if m:
                        seconds += int(m.group(1)) * 3600
                        continue
                    m = re.match(r"(\d+)\s+minute", piece)
                    if m:
                        seconds += int(m.group(1)) * 60
                        continue
                if seconds:
                    return seconds
            except Exception:
                return None

    # Windows fallback: use GetTickCount64 (milliseconds since boot)
    if os.name == 'nt':
        try:
            import ctypes
            if hasattr(ctypes.windll.kernel32, 'GetTickCount64'):
                ms = ctypes.windll.kernel32.GetTickCount64()
                return int(ms // 1000)
            else:
                # GetTickCount (wraps at ~49 days) — still usable for short uptimes
                ms = ctypes.windll.kernel32.GetTickCount()
                return int(ms // 1000)
        except Exception:
            return None

    return None


def format_duration(seconds: int) -> str:
    """Format seconds into a human-friendly uptime string."""
    if seconds is None:
        return "unknown"
    days, rem = divmod(int(seconds), 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days} day{'s' if days != 1 else ''}")
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    if minutes:
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    if secs or not parts:
        parts.append(f"{secs} second{'s' if secs != 1 else ''}")
    return ', '.join(parts)

def parse_command(line):
    """Parse command line with proper quote handling"""
    try:
        parts = shlex.split(line)
        background = False
        if parts and parts[-1] == '&':
            background = True
            parts = parts[:-1]
        return parts, background
    except ValueError as e:
        print(f"{RED}Parse error: {e}{RESET}")
        return None, False

def cleanup_finished_jobs():
    """Remove completed jobs from jobs dictionary"""
    global jobs
    finished = []
    for jid, job in list(jobs.items()):
        proc = job.get('process')
        if proc is None:
            finished.append(jid)
            continue
        if proc.poll() is not None:
            # mark as Done then remove
            job['status'] = 'Done'
            finished.append(jid)
    for jid in finished:
        try:
            del jobs[jid]
        except KeyError:
            pass

# ---------- PIPING ----------
def handle_piping(command, background=False):
    """Handle command pipelines"""
    pipeline = [shlex.split(command_substitution(cmd.strip())) for cmd in command.split("|")]
    pipeline = [expand_wildcards(cmd) for cmd in pipeline if cmd]
    
    if not pipeline:
        return
    
    processes = []
    prev = None
    
    for i, cmd in enumerate(pipeline):
        if i == 0:
            # First command
            prev = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        elif i == len(pipeline) - 1:
            # Last command
            last = subprocess.Popen(cmd, stdin=prev.stdout if prev else None, stderr=subprocess.PIPE)
            processes.append(last)
        else:
            # Middle commands
            prev = subprocess.Popen(cmd, stdin=prev.stdout if prev else None, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        
        if prev:
            processes.append(prev)
    
    if not background:
        # Wait for last process and capture output
        if processes:
            last_process = processes[-1]
            stdout, stderr = last_process.communicate()
            if stdout:
                print(stdout.decode(), end='')
            if stderr:
                print(stderr.decode(), end='', file=sys.stderr)
    else:
        global job_counter
        jobs[job_counter] = {
            'process': processes[-1] if processes else None,
            'command': command
        }
        print(f"[{job_counter}] {processes[-1].pid if processes else 'N/A'} - {command}")
        job_counter += 1

# ---------- REDIRECTION ----------
def execute_command(command, background=False):
    """Execute a single command with redirection support"""
    command = command_substitution(expand_env_vars(command))
    parts, background = parse_command(command)
    
    if not parts:
        return
    
    parts = expand_wildcards(parts)
    
    global job_counter

    # On Windows: if it's a .sh script file, try to run via Git Bash or WSL
    if os.name == 'nt' and parts:
        first = parts[0]
        file_candidate = None
        if first.endswith('.sh'):
            file_candidate = first
        elif first.startswith('./') and first[2:].endswith('.sh'):
            file_candidate = first[2:]
        if file_candidate and (os.path.exists(file_candidate) or os.path.exists(parts[0])):
            script_path = file_candidate if os.path.exists(file_candidate) else parts[0]
            # Prefer Git Bash
            if GIT_BASH:
                try:
                    cmd_list = [GIT_BASH, script_path] + parts[1:]
                    if not background:
                        subprocess.run(cmd_list)
                    else:
                        p = subprocess.Popen(cmd_list)
                        jobs[job_counter] = {'process': p, 'command': command}
                        print(f"[{job_counter}] {p.pid} - {command}")
                        job_counter += 1
                    return
                except Exception as e:
                    log_error(f"Git Bash run error: {e}")
            # Try WSL
            if WSL_AVAILABLE:
                try:
                    escaped = subprocess.list2cmdline([script_path] + parts[1:])
                    if os.path.isabs(script_path):
                        bash_command = escaped
                    else:
                        bash_command = f"./{escaped}"
                    cmd_list = ['wsl', 'bash', '-lc', bash_command]
                    if not background:
                        subprocess.run(cmd_list)
                    else:
                        p = subprocess.Popen(cmd_list)
                        jobs[job_counter] = {'process': p, 'command': command}
                        print(f"[{job_counter}] {p.pid} - {command}")
                        job_counter += 1
                    return
                except Exception as e:
                    log_error(f"WSL run error: {e}")
            print("No bash found (Git Bash or WSL). Install Git Bash or enable WSL to run .sh files on Windows.")
            return

    # Handle output redirection
    if ">" in parts:
        idx = parts.index(">")
        cmd = parts[:idx]
        file = parts[idx+1]
        if not background:
            with open(file, "w") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT)
        else:
            with open(file, "w") as f:
                p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT)
                jobs[job_counter] = {'process': p, 'command': command}
                print(f"[{job_counter}] {p.pid} - {command}")
                job_counter += 1
        return

    # Handle append redirection
    if ">>" in parts:
        idx = parts.index(">>")
        cmd = parts[:idx]
        file = parts[idx+1]
        if not background:
            with open(file, "a") as f:
                subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT)
        else:
            with open(file, "a") as f:
                p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT)
                jobs[job_counter] = {'process': p, 'command': command}
                print(f"[{job_counter}] {p.pid} - {command}")
                job_counter += 1
        return

    # Handle input redirection
    if "<" in parts:
        idx = parts.index("<")
        cmd = parts[:idx]
        file = parts[idx+1]
        if not background:
            with open(file, "r") as f:
                subprocess.run(cmd, stdin=f)
        else:
            with open(file, "r") as f:
                p = subprocess.Popen(cmd, stdin=f)
                jobs[job_counter] = {'process': p, 'command': command}
                print(f"[{job_counter}] {p.pid} - {command}")
                job_counter += 1
        return

    # Handle stderr redirection
    if "2>" in parts:
        idx = parts.index("2>")
        cmd = parts[:idx]
        file = parts[idx+1]
        if not background:
            with open(file, "w") as f:
                subprocess.run(cmd, stderr=f)
        else:
            with open(file, "w") as f:
                p = subprocess.Popen(cmd, stderr=f)
                jobs[job_counter] = {'process': p, 'command': command}
                print(f"[{job_counter}] {p.pid} - {command}")
                job_counter += 1
        return

    # Normal command execution

    if not background:
        subprocess.run(parts)
    else:
        p = subprocess.Popen(parts)
        jobs[job_counter] = {'process': p, 'command': command}
        print(f"[{job_counter}] {p.pid} - {command}")
        job_counter += 1

# ---------- SIGNAL HANDLING ----------
def handle_sigint(signum, frame):
    """Handle Ctrl+C gracefully"""
    print(f"\n{YELLOW}Use 'exit' or 'quit' to exit the shell{RESET}")
    print(get_prompt(), end='', flush=True)

def handle_sigchld(signum, frame):
    """Handle child process termination"""
    cleanup_finished_jobs()

# ---------- MAIN SHELL ----------
def run_shell():
    """Main shell loop"""
    
    # Set up signal handlers
    signal.signal(signal.SIGINT, handle_sigint)
    if hasattr(signal, 'SIGCHLD'):
        signal.signal(signal.SIGCHLD, handle_sigchld)
    
    # Load history
    load_history()
    # Load aliases from config file
    load_aliases()
    
    print(f"{CYAN}Enhanced Python Shell v1.0{RESET}")
    print(f"Type 'help' for available commands, 'exit' to quit\n")
    
    while True:
        try:
            line = input(get_prompt()).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break
        
        if not line:
            continue

        # Split multiple commands
        commands = [cmd.strip() for cmd in line.split(";") if cmd.strip()]
        for command in commands:
            background = False
            if command.endswith("&"):
                background = True
                command = command[:-1].strip()

            command = expand_aliases(command)
            command_history.append(command)
            if readline:
                readline.add_history(command)

            # Built-in commands
            if command in ["exit", "quit"]:
                print("Exiting shell...")
                save_history()
                return
            
            if command == "clear":
                os.system("cls" if os.name == "nt" else "clear")
                continue
            
            if command == "help":
                show_help()
                continue
            
            if command == "pwd":
                print(os.getcwd())
                continue
            
            if command == "history":
                for i, cmd in enumerate(command_history[-20:], 1):  # Show last 20 commands
                    print(f"{i:3d}: {cmd}")
                continue

            if command.startswith("uname"):
                parts = shlex.split(command)
                args = parts[1:]
                # If no args, print system name
                if not args:
                    print(platform.system())
                    continue

                # Collect requested fields
                out = []
                for a in args:
                    if not a.startswith('-'):
                        continue
                    # Handle combined flags like -sr
                    flags = a[1:]
                    for f in flags:
                        if f == 'a':
                            # all: system node release version machine processor
                            out.extend([platform.system(), platform.node(), platform.release(), platform.version(), platform.machine(), platform.processor()])
                        elif f == 's':
                            out.append(platform.system())
                        elif f == 'n':
                            out.append(platform.node())
                        elif f == 'r':
                            out.append(platform.release())
                        elif f == 'v':
                            out.append(platform.version())
                        elif f == 'm':
                            out.append(platform.machine())
                        elif f == 'p':
                            out.append(platform.processor())
                        elif f == 'o':
                            out.append(platform.platform())
                        else:
                            # unknown flag -> ignore
                            continue

                # Remove duplicates while preserving order
                seen = set()
                final = []
                for item in out:
                    if item not in seen:
                        seen.add(item)
                        final.append(item)

                if final:
                    print(' '.join(final))
                else:
                    # fallback
                    print(platform.system())
                continue

            if command.startswith("date"):
                parts = shlex.split(command)
                args = parts[1:]
                use_utc = False
                fmt = None
                for a in args:
                    if a == '-u':
                        use_utc = True
                    elif a.startswith('+'):
                        fmt = a[1:]
                    # ignore other flags for now

                if use_utc:
                    now = datetime.datetime.utcnow()
                else:
                    now = datetime.datetime.now()

                if fmt:
                    try:
                        # Allow users to use common strftime sequences
                        print(now.strftime(fmt))
                    except Exception as e:
                        print(f"{RED}date format error: {e}{RESET}")
                else:
                    # Default format similar to `date` output
                    print(now.strftime('%a %b %d %H:%M:%S %Y'))
                continue

            

            if command.startswith("grep"):
                parts = shlex.split(command)
                args = parts[1:]
                if not args:
                    print("Usage: grep [-r] [-i] [-n] [-l] PATTERN [FILE...]")
                    continue

                # collect flags and positional args
                flags = []
                pos = []
                for a in args:
                    if a.startswith('-') and len(a) > 1:
                        flags.append(a)
                    else:
                        pos.append(a)

                opt_str = ''.join(f.lstrip('-') for f in flags)
                ignore_case = 'i' in opt_str
                recursive = 'r' in opt_str
                show_line_nums = 'n' in opt_str
                list_files = 'l' in opt_str

                if not pos:
                    print("Usage: grep [-r] [-i] [-n] [-l] PATTERN [FILE...]")
                    continue

                pattern = pos[0]
                file_args = pos[1:]

                try:
                    re_flags = re.IGNORECASE if ignore_case else 0
                    regexp = re.compile(pattern, re_flags)
                except re.error as e:
                    print(f"{RED}grep: invalid regex: {e}{RESET}")
                    continue

                targets = []
                if recursive:
                    # recursive behavior: if file patterns provided, expand them recursively
                    if file_args:
                        for pat in file_args:
                            # use glob with ** to search recursively
                            if os.path.isabs(pat):
                                matches = glob.glob(pat, recursive=True)
                            else:
                                matches = glob.glob(os.path.join('**', pat), recursive=True)
                            targets.extend(matches)
                    else:
                        for root, dirs, files in os.walk('.'):
                            for fn in files:
                                targets.append(os.path.join(root, fn))
                else:
                    if file_args:
                        for pat in file_args:
                            targets.extend(expand_wildcards([pat]))

                # If no targets were provided/expanded, read from stdin
                if not targets:
                    try:
                        data = sys.stdin.read()
                        lines = data.splitlines()
                        matched = False
                        for i, line in enumerate(lines, 1):
                            if regexp.search(line):
                                matched = True
                                prefix = f"{i}:" if show_line_nums else ''
                                print(f"{prefix}{line}")
                        if list_files and matched:
                            # stdin cannot provide filename; just print '-' to indicate stdin
                            print('-')
                    except Exception:
                        pass
                    continue

                # remove duplicates while preserving order
                seen = set()
                unique_targets = []
                for t in targets:
                    if t not in seen:
                        seen.add(t)
                        unique_targets.append(t)

                multiple_files = len(unique_targets) > 1

                for fname in unique_targets:
                    try:
                        with open(fname, 'r', errors='replace', encoding='utf-8') as f:
                            matched_file = False
                            for lineno, line in enumerate(f, 1):
                                if regexp.search(line):
                                    matched_file = True
                                    if list_files:
                                        print(fname)
                                        break
                                    parts_out = []
                                    if multiple_files:
                                        parts_out.append(f"{fname}:")
                                    if show_line_nums:
                                        parts_out.append(f"{lineno}:")
                                    parts_out.append(line.rstrip('\n'))
                                    print(''.join(parts_out))
                            # if file matched and list_files, already printed
                    except Exception as e:
                        print(f"{RED}grep error: {e}{RESET}")
                continue

            if command.startswith("cal"):
                parts = shlex.split(command)
                args = parts[1:]

                def print_month(m, y):
                    try:
                        cal = calendar.TextCalendar()
                        print(cal.formatmonth(y, m))
                    except Exception as e:
                        print(f"{RED}cal error: {e}{RESET}")

                # No args -> current month
                if not args:
                    now = datetime.datetime.now()
                    print_month(now.month, now.year)
                    continue

                # Single arg: could be month or year
                if len(args) == 1:
                    a = args[0]
                    # -y year or a 4-digit year
                    if a == '-y':
                        print(calendar.calendar(datetime.datetime.now().year))
                        continue
                    try:
                        n = int(a)
                    except ValueError:
                        print(f"{RED}cal: invalid argument '{a}'{RESET}")
                        continue

                    # if arg > 12 treat as year
                    if n > 12:
                        try:
                            print(calendar.calendar(n))
                        except Exception as e:
                            print(f"{RED}cal error: {e}{RESET}")
                        continue
                    else:
                        # month of current year
                        print_month(n, datetime.datetime.now().year)
                        continue

                # Two args: month year (or -y year)
                if len(args) >= 2:
                    if args[0] == '-y':
                        try:
                            y = int(args[1])
                            print(calendar.calendar(y))
                        except Exception as e:
                            print(f"{RED}cal error: {e}{RESET}")
                        continue

                    try:
                        m = int(args[0])
                        y = int(args[1])
                        if 1 <= m <= 12:
                            print_month(m, y)
                        else:
                            print(f"{RED}cal: invalid month '{m}'{RESET}")
                    except ValueError:
                        print(f"{RED}cal: invalid arguments{RESET}")
                    continue

            if command.startswith("uptime"):
                parts = shlex.split(command)
                # support optional flags later; for now simply print uptime
                secs = get_uptime_seconds()
                if secs is None:
                    print("Uptime information unavailable on this platform")
                else:
                    print(f"up {format_duration(secs)}")
                continue

            # Alias management
            if command == "alias":
                if aliases:
                    for name, val in aliases.items():
                        print(f"alias {name}='{val}'")
                else:
                    print("No aliases defined")
                continue

            if command.startswith("alias "):
                # Define or show a specific alias
                rest = command[6:].strip()
                if not rest:
                    print("Usage: alias name='command'")
                    continue
                if '=' in rest:
                    name, val = rest.split('=', 1)
                    name = name.strip()
                    val = val.strip()
                    if (val.startswith("'") and val.endswith("'")) or (val.startswith('"') and val.endswith('"')):
                        val = val[1:-1]
                    aliases[name] = val
                    save_aliases()
                    continue
                else:
                    name = rest
                    if name in aliases:
                        print(f"alias {name}='{aliases[name]}'")
                    else:
                        print(f"alias: {name}: not found")
                    continue

            if command.startswith("unalias "):
                parts = command.split()
                if len(parts) < 2:
                    print("Usage: unalias <name>")
                    continue
                name = parts[1]
                if name in aliases:
                    del aliases[name]
                    save_aliases()
                    print(f"Removed alias {name}")
                else:
                    print(f"unalias: {name}: not found")
                continue

            if command.startswith("echo ") or command == "echo":
                # Built-in echo command
                echo_text = command[5:] if command.startswith("echo ") else ""
                print(echo_text)
                continue

            if command.startswith("ls"):
                # Built-in ls command with options
                import stat
                args = command.split()[1:]
                show_all = "-a" in args
                long_format = "-l" in args
                target_dir = "."
                for arg in args:
                    if not arg.startswith("-"):
                        target_dir = arg
                try:
                    entries = os.listdir(target_dir)
                    if not show_all:
                        entries = [e for e in entries if not e.startswith('.')]
                    if long_format:
                        for entry in entries:
                            path = os.path.join(target_dir, entry)
                            st = os.stat(path)
                            mode = stat.filemode(st.st_mode)
                            size = st.st_size
                            mtime = time.strftime('%Y-%m-%d %H:%M', time.localtime(st.st_mtime))
                            print(f"{mode} {size:>8} {mtime} {entry}")
                    else:
                        print('  '.join(entries))
                except Exception as e:
                    print(f"{RED}ls error: {e}{RESET}")
                continue

            if command == 'ps':
                try:
                    if os.name == 'nt':
                        subprocess.run(['tasklist'])
                    else:
                        subprocess.run(['ps', '-aux'])
                except Exception as e:
                    print(f"ps error: {e}")
                continue

            if command.startswith("touch"):
                # Built-in touch: create file(s) or update their modification time
                parts = command.split()[1:]
                if not parts:
                    print("Usage: touch <file> [file...]")
                    continue
                for fname in parts:
                    try:
                        # If file exists, update mtime; otherwise create empty file
                        if os.path.exists(fname):
                            os.utime(fname, None)
                        else:
                            # Create any required parent directories? keep simple: create file only
                            open(fname, 'a').close()
                    except Exception as e:
                        print(f"{RED}touch error: {e}{RESET}")
                continue

            # head: head [-n N] file
            if command.startswith("head"):
                parts = shlex.split(command)
                args = parts[1:]
                n = 10
                files = []
                i = 0
                while i < len(args):
                    a = args[i]
                    if a == '-n' and i+1 < len(args):
                        try:
                            n = int(args[i+1])
                        except Exception:
                            n = 10
                        i += 2
                        continue
                    m = re.match(r'-n(\d+)$', a)
                    if m:
                        n = int(m.group(1))
                        i += 1
                        continue
                    files.append(a)
                    i += 1
                if not files:
                    print("Usage: head [-n N] <file>")
                    continue
                path = files[0]
                try:
                    with open(path, 'r', errors='replace', encoding='utf-8') as f:
                        for i, line in enumerate(f):
                            if i >= n:
                                break
                            print(line.rstrip('\n'))
                except Exception as e:
                    print(f"head error: {e}")
                continue

            # tail: tail [-n N] file
            if command.startswith("tail"):
                parts = shlex.split(command)
                args = parts[1:]
                n = 10
                files = []
                i = 0
                while i < len(args):
                    a = args[i]
                    if a == '-n' and i+1 < len(args):
                        try:
                            n = int(args[i+1])
                        except Exception:
                            n = 10
                        i += 2
                        continue
                    m = re.match(r'-n(\d+)$', a)
                    if m:
                        n = int(m.group(1))
                        i += 1
                        continue
                    files.append(a)
                    i += 1
                if not files:
                    print("Usage: tail [-n N] <file>")
                    continue
                path = files[0]
                try:
                    from collections import deque
                    dq = deque(maxlen=n)
                    with open(path, 'r', errors='replace', encoding='utf-8') as f:
                        for line in f:
                            dq.append(line.rstrip('\n'))
                    for line in dq:
                        print(line)
                except Exception as e:
                    print(f"tail error: {e}")
                continue

            if command.startswith("nano"):
                # Built-in nano: open files in the user's editor or a fallback
                parts = shlex.split(command)
                args = parts[1:]
                if not args:
                    print("Usage: nano <file>")
                    continue
                editor_env = os.getenv('EDITOR') or os.getenv('VISUAL')
                for fname in args:
                    try:
                        # Ensure file exists
                        if not os.path.exists(fname):
                            open(fname, 'a').close()

                        if editor_env:
                            cmd = shlex.split(editor_env) + [fname]
                            subprocess.run(cmd)
                        else:
                            if os.name == 'nt':
                                # Use notepad on Windows
                                subprocess.run(["notepad", fname])
                            else:
                                # Prefer nano, then vi, then xdg-open/open
                                if shutil.which('nano'):
                                    subprocess.run(['nano', fname])
                                elif shutil.which('vi'):
                                    subprocess.run(['vi', fname])
                                elif shutil.which('xdg-open'):
                                    subprocess.run(['xdg-open', fname])
                                elif shutil.which('open'):
                                    subprocess.run(['open', fname])
                                else:
                                    print(f"{RED}No suitable editor found. Set the EDITOR environment variable.{RESET}")
                    except Exception as e:
                        print(f"{RED}nano error: {e}{RESET}")
                continue

            # File utilities: ln, cat, cp, mv, rm, mkdir
            if command.startswith("ln"):
                # ln [-s] <target> <linkname>
                parts = shlex.split(command)
                args = parts[1:]
                if not args or len(args) < 2:
                    print("Usage: ln [-s] <target> <linkname>")
                    continue
                try:
                    if args[0] == '-s':
                        if len(args) < 3:
                            print("Usage: ln -s <target> <linkname>")
                            continue
                        target = args[1]
                        linkname = args[2]
                        try:
                            os.symlink(target, linkname)
                            print(f"Soft link created: {linkname} -> {target}")
                        except OSError as e:
                            # Windows: creating symlinks requires SeCreateSymbolicLinkPrivilege
                            # (Administrator) unless Developer Mode is enabled (Windows 10+).
                            winerr = getattr(e, 'winerror', None)
                            if os.name == 'nt' and winerr == 1314:
                                print("ln error: [WinError 1314] A required privilege is not held by the client.")
                                print("To create symbolic links on Windows either: ")
                                print(" - Run your shell as Administrator and try again (e.g. open PowerShell as Admin), or")
                                print(" - Enable Developer Mode: Settings → Update & Security → For developers → Developer mode (Windows 10+), then retry.")
                                print("Alternatively you can create a hard link (if the target is a file on the same NTFS volume).")
                                # Try hard link fallback for files
                                try:
                                    if os.path.isdir(target):
                                        print("Cannot create a hard link for a directory. Please run as Admin or enable Developer Mode to create a symlink for directories.")
                                    else:
                                        os.link(target, linkname)
                                        print(f"Hard link created as fallback: {linkname} -> {target}")
                                except Exception as e2:
                                    print(f"Fallback hard link failed: {e2}")
                            else:
                                print(f"ln error: {e}")
                    else:
                        # hard link: ln <target> <linkname>
                        if len(args) < 2:
                            print("Usage: ln <target> <linkname>")
                            continue
                        target = args[0]
                        linkname = args[1]
                        try:
                            os.link(target, linkname)
                            print(f"Hard link created: {linkname} -> {target}")
                        except OSError as e:
                            # On Windows, hard link creation may also fail for various reasons
                            print(f"ln error creating hard link: {e}")
                except Exception as e:
                    print(f"ln error: {e}")
                continue
            if command.startswith("cat"):
                parts = shlex.split(command)
                args = parts[1:]
                if not args:
                    print("Usage: cat <file> [...]")
                    continue
                for fname in args:
                    try:
                        with open(fname, 'rb') as f:
                            while True:
                                chunk = f.read(8192)
                                if not chunk:
                                    break
                                try:
                                    sys.stdout.buffer.write(chunk)
                                except Exception:
                                    # fallback for text mode
                                    sys.stdout.write(chunk.decode(errors='replace'))
                    except Exception as e:
                        print(f"{RED}cat error: {e}{RESET}")
                continue

            if command.startswith("cp"):
                parts = shlex.split(command)
                args = parts[1:]
                if not args or len([a for a in args if not a.startswith('-')]) < 2:
                    print("Usage: cp [-r] <src> <dest>")
                    continue
                flags = [a for a in args if a.startswith('-')]
                paths = [a for a in args if not a.startswith('-')]
                recursive = any('-r' in f for f in flags)
                dest = paths[-1]
                sources = paths[:-1]
                try:
                    if len(sources) > 1:
                        # dest must be a directory
                        if not os.path.exists(dest):
                            print(f"{RED}cp error: destination '{dest}' does not exist{RESET}")
                        elif not os.path.isdir(dest):
                            print(f"{RED}cp error: destination '{dest}' is not a directory{RESET}")
                        else:
                            for src in sources:
                                if os.path.isdir(src):
                                    if recursive:
                                        shutil.copytree(src, os.path.join(dest, os.path.basename(src)))
                                    else:
                                        print(f"{RED}cp error: '{src}' is a directory (use -r){RESET}")
                                else:
                                    shutil.copy2(src, dest)
                    else:
                        src = sources[0]
                        if os.path.isdir(src):
                            if recursive:
                                shutil.copytree(src, dest)
                            else:
                                print(f"{RED}cp error: '{src}' is a directory (use -r){RESET}")
                        else:
                            # if dest is dir, copy into it
                            if os.path.isdir(dest):
                                shutil.copy2(src, os.path.join(dest, os.path.basename(src)))
                            else:
                                shutil.copy2(src, dest)
                except Exception as e:
                    print(f"{RED}cp error: {e}{RESET}")
                continue

            if command.startswith("mv"):
                parts = shlex.split(command)
                args = parts[1:]
                if len(args) < 2:
                    print("Usage: mv <src> <dest>")
                    continue
                dest = args[-1]
                sources = args[:-1]
                try:
                    if len(sources) > 1:
                        if not os.path.exists(dest) or not os.path.isdir(dest):
                            print(f"{RED}mv error: destination '{dest}' must be an existing directory when moving multiple files{RESET}")
                        else:
                            for src in sources:
                                shutil.move(src, dest)
                    else:
                        shutil.move(sources[0], dest)
                except Exception as e:
                    print(f"{RED}mv error: {e}{RESET}")
                continue

            if command.startswith("rm"):
                parts = shlex.split(command)
                args = parts[1:]
                if not args:
                    print("Usage: rm [-r] [-f] <file> [...]")
                    continue
                flags = [a for a in args if a.startswith('-')]
                targets = [a for a in args if not a.startswith('-')]
                recursive = any('-r' in f for f in flags)
                force = any('-f' in f for f in flags)

                # expand wildcards in targets
                expanded_targets = []
                for t in targets:
                    expanded = expand_wildcards([t])
                    expanded_targets.extend(expanded)

                def _on_rm_error(func, path, exc_info):
                    # Try to change permissions and retry (useful on Windows read-only files)
                    try:
                        import stat
                        os.chmod(path, stat.S_IWRITE)
                        func(path)
                    except Exception:
                        pass

                for t in expanded_targets:
                    try:
                        if os.path.islink(t):
                            # remove symlink
                            os.unlink(t)
                        elif os.path.isdir(t):
                            if recursive:
                                shutil.rmtree(t, onerror=_on_rm_error)
                            else:
                                # attempt to remove empty dir
                                try:
                                    os.rmdir(t)
                                except OSError:
                                    print(f"{RED}rm error: '{t}' is a directory (use -r to remove recursively){RESET}")
                        else:
                            os.remove(t)
                    except Exception as e:
                        if force:
                            continue
                        print(f"{RED}rm error: {e}{RESET}")
                continue

            if command.startswith("mkdir"):
                parts = shlex.split(command)
                args = parts[1:]
                if not args:
                    print("Usage: mkdir [-p] <dir> [...]")
                    continue
                flags = [a for a in args if a.startswith('-')]
                targets = [a for a in args if not a.startswith('-')]
                parents = any('-p' in f for f in flags)
                for d in targets:
                    try:
                        if parents:
                            os.makedirs(d, exist_ok=True)
                        else:
                            os.mkdir(d)
                    except Exception as e:
                        print(f"{RED}mkdir error: {e}{RESET}")
                continue                        
            
            if command.startswith("chmod"):
                parts = shlex.split(command)
                args = parts[1:]
                if not args:
                    print("Usage: chmod [-R] [-v] MODE FILE...")
                    continue

                recursive = False
                verbose = False
                mode_arg = None
                targets = []

                # parse flags
                i = 0
                while i < len(args):
                    a = args[i]
                    if a == '-R':
                        recursive = True
                        i += 1
                        continue
                    if a == '-v':
                        verbose = True
                        i += 1
                        continue
                    # first non-flag is mode
                    mode_arg = a
                    i += 1
                    break

                # remaining args are targets
                targets = args[i:]
                if not mode_arg or not targets:
                    print("Usage: chmod [-R] [-v] MODE FILE...")
                    continue

                # Expand target globs
                expanded = []
                for t in targets:
                    expanded.extend(expand_wildcards([t]))

                if not expanded:
                    print(f"{RED}chmod: no such file or pattern{RESET}")
                    continue

                def apply_chmod(path, mode_arg):
                    try:
                        st = os.stat(path)
                        cur = st.st_mode & 0o777
                        new_mode = cur

                        # numeric mode (octal)
                        if re.fullmatch(r"0?[0-7]{1,4}", mode_arg):
                            new_mode = int(mode_arg, 8)
                        else:
                            # symbolic modes, support simple forms: u/g/o/a [+|-|=] [rwx]+ and comma-separated
                            clauses = mode_arg.split(',')
                            for clause in clauses:
                                m = re.match(r"([ugoa]*)([+\-\=])([rwx]+)", clause)
                                if not m:
                                    # unsupported clause, skip
                                    continue
                                who_str, op, perms = m.groups()
                                if not who_str:
                                    who_str = 'a'

                                perm_val = 0
                                if 'r' in perms:
                                    perm_val |= 4
                                if 'w' in perms:
                                    perm_val |= 2
                                if 'x' in perms:
                                    perm_val |= 1

                                who_map = {'u':6, 'g':3, 'o':0}
                                who_list = list(who_str) if who_str != 'a' else ['u','g','o']

                                if op == '=':
                                    # clear who bits, then set
                                    clear_mask = 0
                                    for w in who_list:
                                        clear_mask |= (7 << who_map[w])
                                    new_mode &= ~clear_mask
                                    for w in who_list:
                                        new_mode |= (perm_val << who_map[w])
                                elif op == '+':
                                    for w in who_list:
                                        new_mode |= (perm_val << who_map[w])
                                elif op == '-':
                                    for w in who_list:
                                        new_mode &= ~(perm_val << who_map[w])

                        os.chmod(path, new_mode)
                        if verbose:
                            print(f"mode of '{path}' changed to {oct(new_mode)}")
                    except PermissionError as e:
                        print(f"{RED}chmod permission error: {e}{RESET}")
                    except FileNotFoundError:
                        print(f"{RED}chmod: file not found: {path}{RESET}")
                    except Exception as e:
                        print(f"{RED}chmod error: {e}{RESET}")

                for p in expanded:
                    if recursive and os.path.isdir(p):
                        for root, dirs, files in os.walk(p):
                            apply_chmod(os.path.join(root), mode_arg) if False else None
                            # apply to directory itself
                            apply_chmod(root, mode_arg)
                            for fn in files:
                                apply_chmod(os.path.join(root, fn), mode_arg)
                    else:
                        apply_chmod(p, mode_arg)

                continue
            if command.startswith("cd"):
                parts = command.split(maxsplit=1)
                if len(parts) == 1:
                    # cd without arguments goes to home directory
                    target = os.path.expanduser("~")
                else:
                    target = parts[1]
                
                if not is_safe_path(target):
                    print(f"{RED}Error: Invalid path{RESET}")
                    continue
                
                try:
                    os.chdir(target)
                except Exception as e:
                    print(f"{RED}Error: {e}{RESET}")
                    log_error(f"CD ERROR: {command} -> {e}")
                continue
            
            if command.startswith("export "):
                parts = command[7:].split('=', 1)
                if len(parts) == 2:
                    var_name, var_value = parts[0].strip(), parts[1].strip()
                    os.environ[var_name] = var_value
                    print(f"Exported {var_name}={var_value}")
                else:
                    print("Usage: export VAR=value")
                continue
            
            if command.startswith("time "):
                real_cmd = command[5:]
                start = time.time()
                try:
                    if "|" in real_cmd:
                        handle_piping(real_cmd, background)
                    else:
                        execute_command(real_cmd, background)
                except Exception as e:
                    print(f"{RED}Error: {e}{RESET}")
                    log_error(f"TIME CMD ERROR: {real_cmd} -> {e}")
                end = time.time()
                if not background:
                    print(f"Execution time: {end-start:.4f} seconds")
                continue

            # Job control commands
            if command == "jobs":
                cleanup_finished_jobs()
                if jobs:
                    print("Background jobs:")
                    for jid, job in jobs.items():
                        status = "Running" if job['process'].poll() is None else "Done"
                        print(f"[{jid}] PID:{job['process'].pid} {status} - {job['command']}")
                else:
                    print("No background jobs")
                continue
            
            if command.startswith("fg"):
                parts = command.split()
                if len(parts) < 2:
                    print("Usage: fg <job_id>")
                    continue
                try:
                    jid = int(parts[1])
                    if jid in jobs:
                        proc = jobs[jid]['process']
                        print(f"Bringing job [{jid}] to foreground: {jobs[jid]['command']}")
                        proc.wait()
                        del jobs[jid]
                    else:
                        print(f"No job with id {jid}")
                except ValueError:
                    print("Invalid job ID")
                continue
            
            if command.startswith("kill"):
                parts = command.split()
                if len(parts) < 2:
                    print("Usage: kill <job_id>")
                    continue
                try:
                    jid = int(parts[1])
                    if jid in jobs:
                        jobs[jid]['process'].terminate()
                        print(f"Killed job [{jid}]")
                        del jobs[jid]
                    else:
                        print(f"No job with id {jid}")
                except ValueError:
                    print("Invalid job ID")
                continue

            # Stop (suspend) a job or pid: stop %jobid | stop pid
            if command.startswith("stop ") or command == "stop":
                parts = command.split()
                if len(parts) < 2:
                    print("Usage: stop %jobid | stop pid")
                    continue
                token = parts[1]
                # job id
                target_pid = None
                if token.startswith('%'):
                    try:
                        jid = int(token[1:])
                        if jid in jobs:
                            target_pid = jobs[jid]['process'].pid
                        else:
                            print("No such job")
                            continue
                    except ValueError:
                        print("Invalid job id")
                        continue
                else:
                    try:
                        target_pid = int(token)
                    except ValueError:
                        print("Invalid pid")
                        continue

                # Try to suspend
                try:
                    if os.name != 'nt':
                        os.kill(target_pid, signal.SIGSTOP)
                        # update job status if tracked
                        for jid, job in jobs.items():
                            if job.get('process') and job['process'].pid == target_pid:
                                job['status'] = 'Stopped'
                        print(f"PID {target_pid} stopped")
                    else:
                        # Windows: try psutil if available
                        try:
                            import psutil
                            p = psutil.Process(target_pid)
                            p.suspend()
                            for jid, job in jobs.items():
                                if job.get('process') and job['process'].pid == target_pid:
                                    job['status'] = 'Stopped'
                            print(f"PID {target_pid} suspended (psutil)")
                        except Exception:
                            print("stop not supported on Windows without 'psutil' or required privileges")
                except Exception as e:
                    print(f"stop error: {e}")
                continue

            # Continue a stopped job (background it): bg %jobid | bg pid
            if command.startswith("bg ") or command == "bg":
                parts = command.split()
                if len(parts) < 2:
                    print("Usage: bg %jobid | bg pid")
                    continue
                token = parts[1]
                target_pid = None
                if token.startswith('%'):
                    try:
                        jid = int(token[1:])
                        if jid in jobs:
                            target_pid = jobs[jid]['process'].pid
                        else:
                            print("No such job")
                            continue
                    except ValueError:
                        print("Invalid job id")
                        continue
                else:
                    try:
                        target_pid = int(token)
                    except ValueError:
                        print("Invalid pid")
                        continue

                try:
                    if os.name != 'nt':
                        os.kill(target_pid, signal.SIGCONT)
                        for jid, job in jobs.items():
                            if job.get('process') and job['process'].pid == target_pid:
                                job['status'] = 'Running'
                        print(f"PID {target_pid} continued")
                    else:
                        try:
                            import psutil
                            p = psutil.Process(target_pid)
                            p.resume()
                            for jid, job in jobs.items():
                                if job.get('process') and job['process'].pid == target_pid:
                                    job['status'] = 'Running'
                            print(f"PID {target_pid} resumed (psutil)")
                        except Exception:
                            print("bg not supported on Windows without 'psutil' or required privileges")
                except Exception as e:
                    print(f"bg error: {e}")
                continue

            # Start a detached process (no job tracking)
            if command.startswith("start ") or command == "start":
                parts = shlex.split(command)
                args = parts[1:]
                if not args:
                    print("Usage: start <command> [args...]")
                    continue
                try:
                    # Cross-platform detach
                    if os.name == 'nt':
                        DETACHED_PROCESS = 0x00000008
                        creationflags = 0
                        if hasattr(subprocess, 'CREATE_NEW_PROCESS_GROUP'):
                            creationflags |= subprocess.CREATE_NEW_PROCESS_GROUP
                        creationflags |= DETACHED_PROCESS
                        p = subprocess.Popen(args, creationflags=creationflags,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, close_fds=True)
                    else:
                        p = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, preexec_fn=os.setpgrp, close_fds=True)
                    print(f"Started detached process PID:{p.pid}")
                except Exception as e:
                    print(f"start error: {e}")
                continue

            # Spawn a process and track it as a background job
            if command.startswith("spawn ") or command == "spawn":
                parts = shlex.split(command)
                args = parts[1:]
                if not args:
                    print("Usage: spawn <command> [args...]")
                    continue
                try:
                    p = subprocess.Popen(args)
                    # ensure we update the module-level counter
                    global job_counter
                    jobs[job_counter] = {'process': p, 'command': ' '.join(args), 'status': 'Running'}
                    print(f"[{job_counter}] {p.pid} - {' '.join(args)}")
                    job_counter += 1
                except Exception as e:
                    print(f"spawn error: {e}")
                continue

            # Piping
            if "|" in command:
                try:
                    handle_piping(command, background)
                except Exception as e:
                    print(f"{RED}Piping error: {e}{RESET}")
                    log_error(f"PIPE ERROR: {command} -> {e}")
                continue

            # Normal execution
            try:
                execute_command(command, background)
            except FileNotFoundError:
                print(f"{RED}Command not found: {command}{RESET}")
                log_error(f"COMMAND NOT FOUND: {command}")
            except Exception as e:
                print(f"{RED}Error: {e}{RESET}")
                log_error(f"RUNTIME ERROR: {command} -> {e}")
    
    # Cleanup on exit
    save_history()

if __name__ == "__main__":
    run_shell()