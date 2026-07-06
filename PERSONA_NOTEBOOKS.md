# Arcade Assistant Persona Notebooks

Created: 2026-06-30
Repo context: `W:\Arcade Assistant Master Build\Arcade Assistant Local`
Observed branch at creation: `chore/golden-prep-2026-06`
Arcade Assistant Supabase ref: `zlkhsxacfyxsctqpvbsh`

## Rule

Before significant work on an Arcade Assistant persona or subsystem, check the matching NotebookLM notebook first. Use these notebooks as the clean forward-going memory layer. Do not use broken git history, quarantined branches, or old mixed notebooks as the primary source of truth unless the persona notebook explicitly points there.

## Notebook Map

| Persona or Area | Notebook ID | Notebook Title |
| --- | --- | --- |
| Mission Control | `98e652c6-2322-4ca8-9c53-c53de31a3f12` | Arcade Assistant Persona Memory - Mission Control Index |
| LoRa | `6e086335-e2ec-4e1e-ab7d-079241b61447` | Arcade Assistant Persona Memory - LoRa |
| Dewey | `7820b28b-0ecb-4300-9945-01cd1b2ca6ee` | Arcade Assistant Persona Memory - Dewey |
| RetroArch | `02c8ac79-bc90-411b-a243-dd2273899c6c` | Arcade Assistant Persona Memory - RetroArch |
| ScoreKeeper Sam | `fbee38d9-9a44-4992-ae41-df0cee07043b` | Arcade Assistant Persona Memory - ScoreKeeper Sam |
| Controller Chuck | `1bd8318d-30e4-4533-87fb-56ccd05ab658` | Arcade Assistant Persona Memory - Controller Chuck |
| Gunner | `be2094ab-8b3a-4514-bca8-ec5ec1dc35a0` | Arcade Assistant Persona Memory - Gunner |
| Vicki | `afa73e10-2859-4677-99c5-8bf4e7bf4243` | Arcade Assistant Persona Memory - Vicki |
| Console Wizard | `7071f03c-e103-425b-b670-cb15bcf6ef63` | Arcade Assistant Persona Memory - Console Wizard |
| LED Blinky | `d81f8c27-3809-47b9-97b4-04b316f77d25` | Arcade Assistant Persona Memory - LED Blinky |

## Query Pattern

Use a targeted query before making a plan:

```powershell
nlm query notebook <notebook-id> "What is the current contract, known state, and open risk for this task?"
```

For cross-persona or repo-discipline questions, start with Mission Control, then query the persona notebook.

## Write-Back Pattern

After meaningful verified progress, write a concise note to the relevant persona notebook:

```powershell
nlm note create <notebook-id> --title "Session Update - YYYY-MM-DD - Short Topic" --content "<verified summary>"
```

Use this note shape:

- Current user-facing symptom or request.
- Files and services touched.
- Exact behavior changed.
- Tests or live checks run.
- Remaining risk or next action.

## Discipline

- Verified facts only. Label hypotheses.
- No silent failure paths.
- No wholesale merges from quarantined or giant branches.
- Human-auditable code remains the standard: fail loud, do not lie, leave the why.
- Customer-demo behavior must be appliance-grade: repeatable, visible, and explainable.
