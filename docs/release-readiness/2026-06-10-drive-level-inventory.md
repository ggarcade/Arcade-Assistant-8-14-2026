# Drive-Level Directory Inventory For D5

Date: 2026-06-10
Branch: `chore/golden-prep-2026-06`
Scope: read-only inventory of legacy directories at `W:\Arcade Assistant Master Build`
Mutation boundary: only this report was written inside `Arcade Assistant Local`

## Executive Decision Table

Use this table for D5. `LIVE` means current source references or recent runtime evidence says the folder can still matter. `DEAD` means no runtime reference was found and the folder is stale/internal/development-only. `UNKNOWN` means there is enough ambiguity that the safe D5 decision is manual review or a targeted follow-up, not automatic deletion.

| Drive-level path | Verdict | Non-coder D5 decision | Why |
| --- | --- | --- | --- |
| `backend\` | DEAD | Safe to scrub/archive after confirming no human-owned notes are hidden there | Contains only an empty `services\` directory; no files. The 2026-05-28 signal is the directory creation time, not an identifiable code change. |
| `frontend\` | DEAD | Safe to scrub/archive | Contains one old LEDBlinky React file from 2026-04-12 outside the real repo; no runtime reference found. |
| `config\` | LIVE | Keep | Current source references `config/mappings/controls.json` and current files include controller and RetroArch profiles. |
| `configs\` | LIVE | Keep | Current source references `configs/ledblinky`, `configs/routing-policy.json`, `configs/teknoparrot-aliases.json`, and emulator path/config data. |
| `prompts\` | UNKNOWN | Keep until Greg chooses between removing the old agent-prompt directory or keeping it as historical reference | Current runtime has fallback code for `<AA_DRIVE_ROOT>\prompts`, but this folder contains agent README material, not the shipping persona prompt files. |
| `templates\` | DEAD | Safe to scrub/archive | Contains prompt/process templates from 2026-04-30; no runtime file-read reference found. |
| `state\` | LIVE | Keep until legacy writers are migrated or explicitly waived | Current code still has drive-root `state\` writers/readers for Console Wizard, mapping recovery, and TeknoParrot launch telemetry. |
| `logs\` | LIVE | Keep until legacy writers are migrated or explicitly waived | Current code still has drive-root `logs\changes.jsonl` paths in Console Wizard, plus older telemetry conventions. |
| `Arcade Assistant\` | LIVE | Keep | Current source writes/reads user tendency profiles under `Arcade Assistant\profiles\{user}\tendencies.json`. |
| `fleet-console\` | DEAD | Safe to scrub/archive | Documentation stub directory only; no runtime reference found. |
| `golden-drive\` | DEAD | Safe to scrub/archive after accepting `docs\clone-procedure.md` as canonical | Superseded planning docs only; the runbook now explicitly supersedes them. |
| `launchbox-plugin\` | DEAD | Safe to scrub/archive | Stale plugin handoff/docs; active repo references point to the maintained repo plugin path, not this drive-level directory. |
| `.vscode\` | DEAD | Safe to scrub/archive | IDE/private session material; no runtime reference found. |
| `.git\` | DEAD, BLOCKING CLONE RISK | Remove from clone target once WO-27 guard passes | It is a dead Git remnant with `objects\` only and no `HEAD`, currently about 137 GB of clone payload. |

Recommended D5 action:

1. Keep `config\`, `configs\`, `state\`, `logs\`, and `Arcade Assistant\` until the referenced legacy paths are migrated or explicitly waived.
2. Treat `prompts\` as a manual-review item because runtime fallback code points at `<AA_DRIVE_ROOT>\prompts`, even though the current contents look like historical agent notes.
3. Allow scrub/archive of `backend\`, `frontend\`, `templates\`, `fleet-console\`, `golden-drive\`, `launchbox-plugin\`, `.vscode\`, and the dead `.git\` remnant.

## Inventory Evidence

Sizes are recursive file lengths reported by PowerShell, not allocation size on disk.

| Subject | Exists | Files | Dirs | Size bytes | Latest recursive write | Latest recursive path | Verdict |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| `backend\` | yes | 0 | 1 | 0 | 2026-06-03 18:36:18 | `backend\services` | DEAD |
| `frontend\` | yes | 1 | 3 | 5,283 | 2026-04-12 15:43:42 | `frontend\src\components\led-blinky\LEDBlinkyPanelNew.jsx` | DEAD |
| `config\` | yes | 7 | 2 | 13,985 | 2026-05-27 21:26:25 | `config\retroarch\8bitdo_ultimate_p1.cfg` | LIVE |
| `configs\` | yes | 59 | 55 | 272,788 | 2026-05-26 21:07:15 | `configs\console_wizard\current\ppsspp` | LIVE |
| `prompts\` | yes | 6 | 5 | 2,467 | 2026-04-30 14:21:03 | `prompts\jules` | UNKNOWN |
| `templates\` | yes | 5 | 0 | 2,597 | 2026-04-30 14:21:03 | `templates\PROMPT_TEMPLATE.md` | DEAD |
| `state\` | yes | 39 | 12 | 1,090,481 | 2026-06-02 08:49:36 | `state\scorekeeper\launches.jsonl` | LIVE |
| `logs\` | yes | 3 | 0 | 752,536 | 2026-06-02 02:05:45 | `logs\changes.jsonl` | LIVE |
| `Arcade Assistant\` | yes | 6 | 7 | 17,134 | 2026-06-09 13:10:24 | `Arcade Assistant\profiles\fergdaddy\tendencies.json` | LIVE |
| `fleet-console\` | yes | 6 | 0 | 3,012 | 2026-04-30 14:19:33 | `fleet-console\NEXT_ACTIONS.md` | DEAD |
| `golden-drive\` | yes | 6 | 0 | 3,417 | 2026-04-30 14:20:25 | `golden-drive\OPEN_RISKS.md` | DEAD |
| `launchbox-plugin\` | yes | 6 | 0 | 2,987 | 2026-04-30 14:19:33 | `launchbox-plugin\NEXT_ACTIONS.md` | DEAD |
| `.vscode\` | yes | 2 | 0 | 81,613 | 2026-04-21 15:28:30 | `.vscode\## 2026-04-10 (Antigravity Session - LoRa...).txt` | DEAD |
| `.git\` | yes | 41,920 | 257 | 137,359,908,196 | 2026-06-09 23:51:52 | `.git\objects\...` | DEAD |

## Reference Evidence

### LIVE: `config\`

Current source references:

- `backend\constants\sanctioned_paths.py:9`: `"config/mappings"`
- `backend\services\mapping_recovery.py:78`: `MAPPING_RELATIVE = Path("config/mappings/controls.json")`
- `backend\services\mapping_dictionary.py:30`: `RELATIVE_PATH = Path("config/mappings/controls.json")`
- `frontend\src\panels\controller\chuckContextAssembler.js:134`: `${AA_DRIVE_ROOT}/config/mappings/controls.json`

Current contents include:

- `config\mappings\controls.json`
- `config\mappings\factory-default.json`
- `config\retroarch\8bitdo_ultimate_p1.cfg`

### LIVE: `configs\`

Current source references:

- `backend\constants\sanctioned_paths.py:12`: `"configs/ledblinky"`
- `backend\services\led_mapping_service.py:61`: `PROFILES_RELATIVE = Path("configs/ledblinky/profiles")`
- `backend\services\led_blinky_translator.py:244`: `SOURCE_RELATIVE_PATH = Path("configs/ledblinky/led_channels.json")`
- `gateway\services\wiring_wizard.js:14`: `configs/ledblinky/led_channels.json`
- `backend\services\adapters\teknoparrot_adapter.py` references `configs\routing-policy.json` and `configs\teknoparrot-aliases.json`.

Current contents include Console Wizard current/default mapping snapshots and routing/emulator config files.

### UNKNOWN: `prompts\`

Runtime fallback code exists:

- `backend\services\blinky_chat_service.py:47`: `_CANONICAL_DRIVE_ROOT / "prompts" / "blinky.prompt"`
- `backend\services\doc_service.py:35`: `_CANONICAL_DRIVE_ROOT / "prompts" / "doc.prompt"`
- `backend\services\chuck_service.py:45`: `_CANONICAL_DRIVE_ROOT / "prompts" / "controller_chuck.prompt"`
- `backend\services\gunner_chat_service.py:39`: `_CANONICAL_DRIVE_ROOT / "prompts" / "gunner.prompt"`
- `backend\services\engineering_bay\ai.py:74`: `_CANONICAL_DRIVE_ROOT / "prompts" / f"{filename}.md"`
- `backend\services\engineering_bay\ai.py:104`: `_CANONICAL_DRIVE_ROOT / "prompts" / f"{filename}.prompt"`
- `backend\services\lora_service.py:33`: `_CANONICAL_DRIVE_ROOT / "prompts" / "lora.prompt"`
- `backend\services\sam_service.py:26`: `_CANONICAL_DRIVE_ROOT / "prompts" / "sam.json"`
- `backend\services\wiz_service.py:41`: `_CANONICAL_DRIVE_ROOT / "prompts" / "controller_wizard.prompt"`
- `backend\services\vicky_service.py:39`: `_CANONICAL_DRIVE_ROOT / "prompts" / "vicky.prompt"`

However, the drive-level folder currently contains only agent/process README files under `antigravity\`, `chatgpt\`, `claude-code\`, `codex\`, and `jules\`. It does not contain the named shipping persona prompt files. That makes it ambiguous: referenced by fallback path shape, but current contents look non-runtime.

### LIVE: `state\`

Current source references:

- `backend\services\console_wizard_manager.py:108`: `STATE_ROOT = Path("state/console_wizard")`
- `backend\services\mapping_recovery.py:79`: `EVENTS_RELATIVE = Path("state/controller/teach_events.jsonl")`
- `backend\services\adapters\teknoparrot_loader_adapter.py:186`: `state_dir = Path(LaunchBoxPaths.AA_DRIVE_ROOT) / "state"`

Current contents include recent files:

- `state\scorekeeper\launches.jsonl`, modified 2026-06-02
- `state\controller\baseline.json`, modified 2026-05-27

### LIVE: `logs\`

Current source references:

- `backend\services\console_wizard_manager.py:110`: `LOG_RELATIVE = Path("logs/changes.jsonl")`
- `backend\services\console_wizard_manager.py:1267`: `log_path = self.drive_root / self.LOG_RELATIVE`
- `backend\services\console_wizard_manager.py:4430`: `log_path = self.drive_root / self.LOG_RELATIVE`

Current contents include recent files:

- `logs\changes.jsonl`, modified 2026-06-02
- `logs\startup-times.jsonl`
- `logs\frontend_errors.jsonl`

### LIVE: `Arcade Assistant\`

Current source references:

- `backend\services\gamepad_preferences.py:44`: `return drive_root / "Arcade Assistant" / "profiles"`
- `backend\services\gamepad_preferences.py:296`: `Arcade Assistant/profiles/{safe_user}/tendencies.json`
- `frontend\src\panels\controller\chuckContextAssembler.js:135`: `${AA_DRIVE_ROOT}/Arcade Assistant/profiles/{userId}/tendencies.json`

Current contents include recently updated user profiles:

- `Arcade Assistant\profiles\fergdaddy\tendencies.json`, modified 2026-06-09
- `Arcade Assistant\profiles\sarah\tendencies.json`, modified 2026-06-02

### DEAD: `backend\`

Current filesystem evidence:

- `backend\` contains only `backend\services\`.
- There are no files under the drive-level `backend\`.
- `backend\` directory creation time is 2026-05-28 17:36:17.
- `backend\services\` last-write time is 2026-06-03 18:36:18.

Special attention finding: the advisor note asked what modified drive-level `backend\` on 2026-05-28. Current disk evidence shows only an empty directory tree, so the identifiable 2026-05-28 event is creation of the drive-level `backend\` directory itself. There are no files left there to identify a writer or content change.

### DEAD: `frontend\`

Current filesystem evidence:

- Contains only `frontend\src\components\led-blinky\LEDBlinkyPanelNew.jsx`.
- Last write is 2026-04-12.
- No runtime reference to this drive-level frontend path was found.

### DEAD: `templates\`

Current filesystem evidence:

- Five markdown templates from 2026-04-30.
- No runtime file-read reference to the drive-level folder was found.

### DEAD: `fleet-console\`

Current filesystem evidence:

- Six small handoff/planning files from 2026-04-30.
- No runtime reference found.

### DEAD: `golden-drive\`

Current filesystem evidence:

- Six planning documents from 2026-04-30.
- `docs\clone-procedure.md` now explicitly supersedes these external planning documents.

### DEAD: `launchbox-plugin\`

Current filesystem evidence:

- Six small handoff/planning files from 2026-04-30.
- Runtime/plugin work in the repo points at the maintained repo plugin structure. Audit references identify the old LaunchBox plugin material as legacy.

### DEAD: `.vscode\`

Current filesystem evidence:

- Two IDE/session files.
- No runtime reference found.

### DEAD: `.git\`

Current filesystem evidence:

- `Test-Path 'W:\Arcade Assistant Master Build\.git\HEAD'` returned `False`.
- The folder contains `objects\` only.
- Recursive size is about 137 GB.

This is the clearest drive-level clone risk in D5. It is dead as a Git repository and expensive to clone.

## Clone-Risk Notes Not Touched

- Both identity roots still exist: `W:\Arcade Assistant Master Build\.aa` and `W:\Arcade Assistant Master Build\Arcade Assistant Local\.aa`. WO-27/WO-09 own gating/scrub behavior for this.
- `state\` and `logs\` are legacy but still referenced. They should not be added to a scrub list until the code paths above are migrated or Greg explicitly accepts a clone-time reset policy.
- `prompts\` is ambiguous because the runtime fallback path exists, but current drive-level contents do not match shipping prompt filenames. Do not scrub automatically without D5.
- No drive-level files were modified persistently while collecting this inventory.
