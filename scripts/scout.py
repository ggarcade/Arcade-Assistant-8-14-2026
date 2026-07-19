"""
Scout — Local Ollama Agent Harness for AI-Hub.

Gives any AI-Hub agent (Antigravity, Codex, Grok, etc.) the ability to offload
context-heavy file scanning, code analysis, and summarization to a local Gemma 4
model running on Ollama.

Usage:
    python scripts/scout.py "Summarize every Python file in backend/services"
    python scripts/scout.py --root "W:\\some\\path" "Find all TODO comments"
    python scripts/scout.py --model gemma4:e4b "List test files"

The output is a condensed markdown report printed to stdout (and optionally
saved to logs/scout-reports/).

Safety: READ-ONLY. Scout never writes to the codebase. Only the output
report is written, and only to the logs directory.
"""

import argparse
import glob
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# ponytail: stdlib 'requests' equivalent — urllib is stdlib, no pip needed.
import urllib.request
import urllib.error

# ── Configuration ────────────────────────────────────────────────────────────

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.getenv("SCOUT_MODEL", "gemma4:12b")
MAX_ITERATIONS = int(os.getenv("SCOUT_MAX_ITERATIONS", "20"))
MAX_FILE_LINES = 300  # Max lines to return per read_file call
REPORT_DIR = Path(__file__).resolve().parent.parent / "logs" / "scout-reports"

# ── Tool Definitions (Ollama native format) ──────────────────────────────────

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files and subdirectories in a directory. Returns names, types (file/dir), and sizes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Absolute or relative path to the directory to list."
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": f"Read the contents of a file. Returns up to {MAX_FILE_LINES} lines at a time. Use start_line and end_line to paginate through large files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file to read."
                    },
                    "start_line": {
                        "type": "integer",
                        "description": "1-indexed start line (inclusive). Defaults to 1."
                    },
                    "end_line": {
                        "type": "integer",
                        "description": f"1-indexed end line (inclusive). Defaults to {MAX_FILE_LINES}."
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "grep_search",
            "description": "Search for a text pattern across files. Returns matching filenames, line numbers, and line content. Supports glob filtering.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "The text pattern to search for."
                    },
                    "path": {
                        "type": "string",
                        "description": "Directory or file path to search within."
                    },
                    "includes": {
                        "type": "string",
                        "description": "Glob pattern to filter files, e.g. '*.py' or '*.js'. Optional."
                    }
                },
                "required": ["pattern", "path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "task_complete",
            "description": "Call this when you have finished the task. Provide your final findings as the content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {
                        "type": "string",
                        "description": "The final markdown report of your findings."
                    }
                },
                "required": ["content"]
            }
        }
    }
]

# ── Tool Implementations ─────────────────────────────────────────────────────

def _resolve_path(path_str: str, root: str) -> Path:
    """Resolve a path relative to the sandbox root. Prevents path traversal."""
    p = Path(path_str)
    if not p.is_absolute():
        p = Path(root) / p
    p = p.resolve()
    root_resolved = Path(root).resolve()
    # Safety: must stay within root
    if not str(p).startswith(str(root_resolved)):
        raise ValueError(f"Path {p} is outside the sandbox root {root_resolved}")
    return p


def tool_list_dir(args: dict, root: str) -> str:
    path = _resolve_path(args.get("path", "."), root)
    if not path.is_dir():
        return f"Error: {path} is not a directory or does not exist."
    entries = []
    try:
        for item in sorted(path.iterdir()):
            if item.name.startswith("."):
                continue  # Skip hidden
            if item.is_dir():
                entries.append(f"  [DIR]  {item.name}/")
            else:
                size_kb = item.stat().st_size / 1024
                entries.append(f"  [FILE] {item.name} ({size_kb:.1f} KB)")
    except PermissionError:
        return f"Error: Permission denied for {path}"
    if not entries:
        return f"Directory {path} is empty."
    return f"Contents of {path}:\n" + "\n".join(entries[:100])  # Cap at 100 entries


def tool_read_file(args: dict, root: str) -> str:
    path = _resolve_path(args.get("path", ""), root)
    if not path.is_file():
        return f"Error: {path} is not a file or does not exist."
    start = max(1, args.get("start_line", 1))
    end = args.get("end_line", start + MAX_FILE_LINES - 1)
    end = min(end, start + MAX_FILE_LINES - 1)  # Enforce cap
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            all_lines = f.readlines()
    except PermissionError:
        return f"Error: Permission denied for {path}"
    total = len(all_lines)
    selected = all_lines[start - 1:end]
    result_lines = []
    for i, line in enumerate(selected, start=start):
        result_lines.append(f"{i}: {line.rstrip()}")
    header = f"File: {path} (lines {start}-{min(end, total)} of {total})"
    return header + "\n" + "\n".join(result_lines)


def tool_grep_search(args: dict, root: str) -> str:
    pattern = args.get("pattern", "")
    path = _resolve_path(args.get("path", "."), root)
    includes = args.get("includes", "")
    if not pattern:
        return "Error: pattern is required."

    results = []
    max_results = 30

    SKIP_DIRS = {"node_modules", ".git", "dist", "__pycache__", ".playwright-mcp", "frontend/dist"}
    SKIP_EXTS = {".png", ".jpg", ".mp4", ".zip", ".gz", ".woff2", ".ico", ".json", ".xml"}
    MAX_FILES_TO_SCAN = 200  # Safety cap — don't scan entire massive repos

    if path.is_file():
        files_to_search = [path]
    elif path.is_dir():
        if includes:
            files_to_search = list(path.rglob(includes))[:MAX_FILES_TO_SCAN]
        else:
            files_to_search = [
                f for f in path.rglob("*")
                if f.is_file() and not any(skip in f.parts for skip in SKIP_DIRS)
            ][:MAX_FILES_TO_SCAN]
    else:
        return f"Error: {path} does not exist."

    for fpath in files_to_search:
        if len(results) >= max_results:
            break
        # Skip binary / large files
        if fpath.stat().st_size > 2_000_000:
            continue
        if fpath.suffix in SKIP_EXTS:
            continue
        try:
            with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                for line_num, line in enumerate(f, 1):
                    if pattern.lower() in line.lower():
                        results.append(f"  {fpath.relative_to(Path(root).resolve())}:{line_num}: {line.rstrip()[:120]}")
                        if len(results) >= max_results:
                            break
        except (PermissionError, OSError):
            continue

    if not results:
        return f"No matches for '{pattern}' in {path}"
    header = f"Search results for '{pattern}' ({len(results)} matches, capped at {max_results}):"
    return header + "\n" + "\n".join(results)


TOOL_DISPATCH = {
    "list_dir": tool_list_dir,
    "read_file": tool_read_file,
    "grep_search": tool_grep_search,
}

# ── Ollama API ───────────────────────────────────────────────────────────────

def ollama_chat(model: str, messages: list, tools: list) -> dict:
    """Send a chat request to Ollama with tool definitions."""
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "tools": tools,
        "stream": False,
        "options": {"num_ctx": 8192},  # ponytail: keep context small for speed
        "think": False,  # Disable thinking mode — we want direct output, not reasoning tokens
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        return {"error": f"Ollama connection failed: {e}"}
    except json.JSONDecodeError as e:
        return {"error": f"Invalid JSON from Ollama: {e}"}


# ── Agent Loop ───────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are Scout, a local file analysis agent. You have tools to read files, list directories, and search for patterns.

Your job: complete the user's task by using your tools, then call task_complete with a concise markdown report.

CRITICAL RULES:
- STAY ON TASK. Only explore files directly relevant to the user's request. Do NOT wander into unrelated directories or grep for unrelated patterns.
- FINISH FAST. Once you have enough information to answer the task, call task_complete IMMEDIATELY. Do not keep exploring.
- You have a maximum of 20 tool calls. Budget them wisely — do not waste calls re-reading files you already read.
- Use list_dir to find files, read_file to examine them, grep_search to find patterns.
- Do NOT grep the entire root directory. Always specify a subdirectory or use the includes filter.
- Keep your final report concise: markdown headers, bullet points, file:line references.
- All paths are relative to the sandbox root unless absolute.
"""


def run_scout(task: str, root: str, model: str) -> str:
    """Run the Scout agent loop and return the final report."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Task: {task}\n\nSandbox root: {root}"},
    ]

    print(f"\n🔍 Scout starting — model: {model}, root: {root}", file=sys.stderr)
    print(f"📋 Task: {task}\n", file=sys.stderr)

    start_time = time.time()
    tool_call_count = 0
    TOOL_BUDGET = 10  # After this many tool calls, force a summary

    # ── Phase 1: Tool exploration ────────────────────────────────────────
    for iteration in range(1, MAX_ITERATIONS + 1):
        iter_start = time.time()
        print(f"  [{iteration}/{MAX_ITERATIONS}] ", end="", file=sys.stderr, flush=True)

        # If we've used enough tool calls, move to summary phase
        if tool_call_count >= TOOL_BUDGET:
            print("📊 Tool budget reached, moving to summary phase.", file=sys.stderr)
            break

        response = ollama_chat(model, messages, TOOLS)

        if "error" in response:
            print(f"❌ {response['error']}", file=sys.stderr)
            return f"# Scout Error\n\n{response['error']}"

        message = response.get("message", {})
        tool_calls = message.get("tool_calls", [])
        content = message.get("content", "")
        iter_elapsed = time.time() - iter_start

        # Text response with no tool calls — model may be done
        if not tool_calls:
            print(f"💬 Text ({iter_elapsed:.1f}s)", file=sys.stderr)
            if content and content.strip():
                # Model produced text without tools — might be the report
                messages.append({"role": "assistant", "content": content})
                # Give it one more chance to use tools, but don't loop forever
                if tool_call_count == 0:
                    messages.append({
                        "role": "user",
                        "content": "Use the list_dir and read_file tools to gather information, then summarize your findings."
                    })
                else:
                    # Model has already done some tool calls and is now giving text — go to summary
                    print("  📊 Model switched to text after tool calls, moving to summary.", file=sys.stderr)
                    break
            continue

        # Process tool calls
        messages.append(message)

        for tc in tool_calls:
            fn_name = tc.get("function", {}).get("name", "")
            fn_args = tc.get("function", {}).get("arguments", {})

            # task_complete = we're done
            if fn_name == "task_complete":
                elapsed = time.time() - start_time
                report = fn_args.get("content", content or "No findings.")
                print(f"✅ Complete ({iter_elapsed:.1f}s, total: {elapsed:.1f}s)", file=sys.stderr)
                return report

            # Execute tool
            if fn_name in TOOL_DISPATCH:
                tool_call_count += 1
                print(f"🔧 {fn_name}({json.dumps(fn_args)[:60]}) ", end="", file=sys.stderr, flush=True)
                try:
                    result = TOOL_DISPATCH[fn_name](fn_args, root)
                except Exception as e:
                    result = f"Error executing {fn_name}: {e}"
                print(f"({iter_elapsed:.1f}s) [{tool_call_count}/{TOOL_BUDGET}]", file=sys.stderr)
                messages.append({"role": "tool", "content": result})
            else:
                messages.append({"role": "tool", "content": f"Unknown tool: {fn_name}"})

    # ── Phase 2: Forced summary (no tools) ───────────────────────────────
    print(f"\n  [SUMMARY] Asking model to summarize findings...", file=sys.stderr, flush=True)
    messages.append({
        "role": "user",
        "content": (
            "You have finished exploring. Based on everything you read above, "
            "write a concise markdown report answering the original task. "
            "Do NOT call any tools. Just write the report directly."
        )
    })

    # Call WITHOUT tools so model must produce text
    summary_response = ollama_chat(model, messages, tools=[])
    elapsed = time.time() - start_time

    if "error" in summary_response:
        print(f" ❌ {summary_response['error']}", file=sys.stderr)
        return f"# Scout Error\n\n{summary_response['error']}"

    report = summary_response.get("message", {}).get("content", "")
    if report and report.strip():
        print(f"  ✅ Report generated (total: {elapsed:.1f}s)", file=sys.stderr)
        return report.strip()

    print(f"  ⚠️ Empty summary (total: {elapsed:.1f}s)", file=sys.stderr)
    return "# Scout Report\n\nModel completed tool exploration but produced no summary."


# ── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Scout — Local Ollama agent for file scanning and code analysis."
    )
    parser.add_argument("task", help="The task to perform, in natural language.")
    parser.add_argument(
        "--root", default=str(Path(__file__).resolve().parent.parent),
        help="Sandbox root directory (default: AI-Hub root)."
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Ollama model (default: {DEFAULT_MODEL}).")
    parser.add_argument("--save", action="store_true", help="Save report to logs/scout-reports/.")

    args = parser.parse_args()

    report = run_scout(args.task, args.root, args.model)

    # Output
    print("\n" + report)

    if args.save:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%d-%H%M%S")
        out_path = REPORT_DIR / f"scout-{ts}.md"
        out_path.write_text(report, encoding="utf-8")
        print(f"\n📄 Report saved to {out_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
