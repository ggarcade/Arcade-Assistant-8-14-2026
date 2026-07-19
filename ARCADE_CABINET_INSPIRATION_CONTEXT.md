# Arcade Cabinet X-Men Control Panel Inspiration Project - Session Context

**Date:** 2026-06-27  
**Session Summary for Future Instances**

## Project Overview
We are developing a workflow to generate high-quality, **consistent inspiration images** for custom arcade cabinet control panels. 

The current focus is an **ultra-realistic X-Men theme** for a 2-player 8-button control panel. 

The goal is to create professional-looking visuals that can be shown to customers. These inspirations must use the user's **exact button and joystick layout** for consistency (not approximate). The user can then use these as references when building or pitching cabinets.

Key philosophy:
- Strict fidelity to user's provided layout geometry.
- Use user's own reference art/sources for style.
- Generate multiple variations so the user can see options.
- Full cabinet views will come later; current phase is focused on control panel details.

## Critical Locations (Work Environment)

**Primary Work Directory (where almost all activity happens):**
`C:\Users\Dad's PC\Desktop\Grok image artwork for social media`

**Dedicated Inspiration Folder (created this session):**
`C:\Users\Dad's PC\Desktop\Grok image artwork for social media\inspiration`

Inside `inspiration\`:
- `README.md` — explains the folder purpose, how to use it, and the "perpendicular cabinet" rule.
- Subfolders created for organization:
  - `x-men\` — contains the user's 13-14 X-Men reference sources.
  - `control_panels\` — the most important subfolder right now.
  - `previous_mockups\`, `street_fighter_vs_tekken\`, `character_references\`, `logos_and_branding\`

**X-Men Sources (provided by user):**
`...\inspiration\x-men\`
- Many `download (N).jpeg` files
- `house-of-x-powers-of-x-hickman-x-men-scaled-1.jpg`
- `X-men_arcade_side_art_1200x1200.jpg` (very useful — actual existing X-Men arcade artwork)
- `xmcc02h-x-men-omnibus-vol-2-book.jpg`
- Other images and generated references

**Control Panel Work:**
`...\inspiration\x-men\control_panels\`

Key files here:
- `Two-player arcade panel without background.png` — **This is the user's exact layout reference.** Use this image as a reference in image_edit calls. It shows precise joystick and 8-button positions.
- `create_standard_layout.py` — Python script (using Pillow) that can generate clean labeled layout diagrams. Currently set up for 8-button. Edit positions here if user provides exact measurements.
- `standard_8button_control_panel_layout.png` — Clean diagram version of the layout.
- Generated X-Men control panel inspirations (use these as examples of output):
  - `xmen_control_panel_using_exact_user_layout.jpg`
  - `xmen_control_panel_8button_consistent.jpg`
  - `xmen_control_panel_classic_arcade_style.jpg`
  - `xmen_control_panel_modern_house_of_x_style.jpg`
  - Others from earlier iterations

**Other Theme Work (for reference):**
- `...\theme_versions\` — Contains SF vs Tekken versions (different bases and styles).
- `...\hulk_versions\` — Previous multi-iteration Hulk experiments showing style progression (comic → mature → darker realistic).

**Documentation:**
- `ARCADE_CABINET_IMAGE_EDITING_WORKFLOW.md` (in the root of the Grok work folder) — Full workflow document created earlier.
- This current file (`ARCADE_CABINET_INSPIRATION_CONTEXT.md`) — placed in AI-Hub root for easy discovery.

**AI-Hub Root (declared workspace):**
`C:\Users\Dad's PC\Desktop\AI-Hub`

Note: While the system declares AI-Hub as the workspace, the actual image work and file organization is happening in the "Grok image artwork for social media" folder on Desktop.

## Established Process & Learnings

1. **User provides sources**
   - Exact layout diagram (no background preferred) → critical for consistency.
   - X-Men reference art (multiple images).
   - Base cabinet photos when ready for full panels.

2. **Create consistent inspirations**
   - Use `image_edit` tool.
   - Pass the user's exact layout PNG as a reference image (first in the list).
   - Pass one or more X-Men art images as style references.
   - Prompt must be very explicit:
     - "Use the exact button and joystick positions from the provided layout image."
     - "Do not move or alter any controls."
     - "Straight-on perpendicular view" (very important — user hates tilted cabinets).
     - Ultra-realistic / professional printed vinyl look.
   - Generate multiple versions with different artistic approaches using different source images.

3. **Tools Created for Consistency**
   - Python script in `control_panels\`: `create_standard_layout.py`
     - Generates clean PNG diagrams with labeled buttons.
     - Easy to edit coordinates when user shares precise measurements from Cabinet Vision.
   - We now have both the user's raw layout PNG and a generated diagram version.

4. **Important Rules (Breadcrumbs)**
   - **Perpendicular rule**: Always force the output to show the panel/cabinet perfectly straight-on. The user explicitly said tilted views ruin the magic for customers.
   - Button layout must be consistent across all inspirations for the same player count.
   - When user shares new layouts (they mentioned a 4-player example is coming), immediately incorporate the new PNG as the reference.
   - Use the user's actual sources (not generic knowledge) for the art style.

5. **Current Status (as of this session)**
   - 2-player 8-button layout locked in via user's provided PNG.
   - Multiple X-Men control panel variations generated (classic arcade style + modern House of X style).
   - Good variety in character focus while keeping layout identical.
   - User is happy with the direction and the use of their sources.
   - We have a reusable system for when new themes or layouts appear.

## Recommended Next Steps (When Resuming)

1. User will share:
   - Their 4-player layout image.
   - Possibly Cabinet Vision drawings/exports.
   - More specific feedback on the generated panels.

2. When new layout arrives:
   - Copy it into `...\inspiration\x-men\control_panels\`
   - Update `create_standard_layout.py` with the exact positions if they provide measurements.
   - Generate new inspirations using the new layout PNG as reference.

3. Future work:
   - Apply consistent control panels to full cabinet base photos (user has provided several cabinet images in `source\`).
   - Expand to other themes (they previously explored Hulk and SF vs Tekken).
   - Create full cabinet mockups once control panel language is solid.

4. When using image tools:
   - Always include the exact user layout image as a reference.
   - Use multiple references when possible (layout + style refs).
   - Be very specific in prompts about not moving controls.

## Quick Commands / Tips for Next Session

- Main inspiration work lives in the Desktop "Grok image artwork for social media" folder.
- Always check `inspiration\x-men\control_panels\` first — the user's current layout and latest outputs are there.
- To generate new version: Use `image_edit` with the layout PNG + style images.
- Run the Python script if you need a fresh clean diagram: `python create_standard_layout.py`
- The workflow doc in the Grok folder root has more technical details on prompting.

---

This file was created at the end of the 2026-06-27 session to preserve context across reboots and future interactions.

**Last updated:** 2026-06-27

User quote (paraphrased): "I have an 8-button layout that is my control panel... I think I actually have some things I can show you that would help with this." 

We are on the right track with using the exact user-provided layout PNG + their art references.