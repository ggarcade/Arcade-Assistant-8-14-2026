# Task Dispatch System

> **Purpose:** Offload grunt work to local scripts and AI, preserving cloud model context for high-value tasks.

## How It Works

1. **Antigravity** (cloud model) writes a task spec JSON into `tasks/active/`
2. **You or a script** runs `scripts/run-task.ps1 -TaskFile tasks/active/<task>.json`
3. The runner executes the command, captures output to `tasks/logs/`
4. A summary is written to `tasks/summaries/`
5. The spec is moved to `tasks/completed/`
6. **Antigravity** reads the summary (20 lines, not 2,000)

## Task Spec Format

```json
{
  "task_id": "descriptive-name-YYYYMMDD",
  "type": "script",
  "description": "What this task does in plain English",
  "command": "the command to run",
  "cwd": "working directory (absolute path)",
  "log_file": "tasks/logs/<task_id>.log",
  "summary_file": "tasks/summaries/<task_id>.md",
  "on_error": "log_and_continue",
  "needs_ai": false
}
```

For AI-assisted tasks, set `"needs_ai": true` and add:
```json
{
  "ai_model": "gemma3:27b",
  "ai_endpoint": "http://localhost:11434"
}
```

## Directory Structure

```
tasks/
├── README.md          ← You are here
├── active/            ← Task specs waiting to be run
├── completed/         ← Finished task specs
├── logs/              ← Raw execution output
└── summaries/         ← Human-readable result summaries
```

## Running a Task

```powershell
# Run a specific task
.\scripts\run-task.ps1 -TaskFile tasks\active\my-task.json

# Run all active tasks sequentially
.\scripts\run-task.ps1 -All
```
