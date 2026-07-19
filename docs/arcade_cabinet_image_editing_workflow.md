# Arcade Cabinet Image Editing Workflow

**Status**: Proven through multiple Hulk theme iterations on real cabinet photos (2026-06).

## Why This Workflow Exists

Chat image attachments have a hard ~16 million pixel decode limit. High-resolution photos of custom arcade cabinets (often 6000-7000px wide) get dropped before the model can use them.

This process bypasses the limit by:
- Working with local files on disk.
- Resizing intelligently when needed.
- Using extremely precise prompting with `image_edit` to preserve physical cabinet structure while completely replacing the artwork.

## Core Principles (Hard Lessons)

1. **Structure is sacred** — The physical cabinet (shape, bezel, control panel layout, trim, perspective, lighting, shadows) must stay 100% identical. Only the printed graphics change.
2. **Prompt precision beats everything** — Vague prompts produce bad results. Specific, locked prompts produce professional output.
3. **Local paths > attachments** for large work.
4. **Iterate narrowly** — Big changes = fresh source. Style/tone shifts = edit the previous result.
5. **Version everything** — Keep comic, mature, dark, etc. versions side-by-side for comparison.

## Step-by-Step Process

### 1. Source Preparation
- User provides photo of a real custom arcade cabinet.
- If the attachment is too large (e.g. 6960x4640), locate the original file on disk.
- Common locations from past work:
  - Desktop
  - "Grok image artwork for social media" folder
  - Thumbnail Generator project cache folders

### 2. Resize (When Needed)
Use this PowerShell pattern (high quality bicubic):

```powershell
Add-Type -AssemblyName System.Drawing
$source = "C:\path\to\original.jpg"
$target = "C:\path\to\resized.png"
$img = [System.Drawing.Image]::FromFile($source)
$maxSide = 3500
$ratio = [math]::Min($maxSide / $img.Width, $maxSide / $img.Height)
$newW = [int][math]::Round($img.Width * $ratio)
$newH = [int][math]::Round($img.Height * $ratio)

$bmp = New-Object System.Drawing.Bitmap($newW, $newH)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
$g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
$g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
$g.DrawImage($img, 0, 0, $newW, $newH)
$bmp.Save($target, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose(); $img.Dispose()
```

Target: ~3200-3500px on longest side (well under 16M pixels).

Save as PNG for best quality.

### 3. Folder Organization (Recommended)

```
C:\Users\...\Desktop\Grok image artwork for social media\
├── arcade_cabinet_resized.png          # main working source
├── source\                             # clean originals
├── theme_versions\                     # or specific like hulk_versions\
│   ├── theme_cabinet_comic.jpg
│   ├── theme_cabinet_mature.jpg
│   └── theme_cabinet_darker_realistic.jpg
└── ARCADE_CABINET_IMAGE_EDITING_WORKFLOW.md
```

### 4. The image_edit Call

Use either:
- Local absolute path (preferred for reliability)
- `[Image #1]` when the user just attached a usable-size image

**Base Prompt Template** (copy and adapt):

```
Recreate this exact photograph of a custom arcade cabinet but change only the graphic artwork to [THEME].

Preserve the cabinet's physical structure, shape, proportions, camera angle, perspective, [specific visible details: purple trim, control panel layout, joysticks, buttons, screen bezel, marquee, coin door if visible, etc.] 100% exactly.

Only redesign the graphic artwork and illustrations on the side panels, front, control panel surface, and marquee.

[DETAILED ART DIRECTION]

Professional high-end custom arcade cabinet vinyl graphics quality. Clean bold lines, strong contrast, perfect alignment to the physical panels, premium printed art look.
```

**Critical additions for good results**:
- List every structural element you can see.
- For specific element placement: "Specifically strengthen the control panel (the front deck): place a large dynamic [character] face in an intense [pose]..."
- Style language: "mature art book", "cinematic low-key lighting", "gritty realistic", "dramatic atmosphere", "dynamic action pose".
- Quality anchors: "premium custom arcade cabinet artwork", "high detail without AI mush", "looks like real expensive vinyl wrap".

### 5. Iteration Techniques

**Style shift** (e.g. comic → darker realistic):
Use the previous output file as the source image.
Prompt example:
"Keep the exact composition, every placement, cabinet structure, and element positions identical. Only re-render the artistic style to be significantly darker and more realistic. Deeper shadows, cinematic moody lighting, realistic anatomy and textures..."

**Big theme change**:
Go back to the clean resized source PNG when possible.

### 6. Version Naming Convention

`[theme]_from_[cabinet_source]_[style].jpg`

Examples:
- `hulk_from_tmnt_cabinet.jpg`
- `hulk_from_tmnt_mature_artbook.jpg`
- `hulk_from_tmnt_darker_realistic.jpg`

### 7. Common Pitfalls & Fixes

- Too bright / cartoony → Add "darker tone", "mature", "cinematic", "low-key lighting", "sophisticated palette".
- Wrong element placement → Be hyper-specific ("on the control panel deck", "left side art", "marquee center").
- Cabinet looks distorted → Strengthen the "preserve physical structure... 100% exactly" sentence.
- Looks AI-generated → Add "professional printed vinyl", "high-end custom cabinet art", "clean lines, no artifacts".

## Street Fighter vs Tekken Project Notes

**Theme Direction**:
- Crossover versus concept.
- Dynamic rivalries (Ryu vs Kazuya, Chun-Li vs Nina, etc.).
- Clashing or split designs.
- Bold "Street Fighter vs Tekken" branding.
- High-energy fighting game cabinet aesthetic but elevated.

**Base Cabinet**:
Use the known resized source when available:
`C:\Users\Dad's PC\Desktop\Grok image artwork for social media\arcade_cabinet_resized.png`

Or ask user for a preferred base photo.

**Prompt Starting Point** (adapt from template above):
Emphasize:
- Street Fighter red/blue energy + Tekken purple/dark tones clashing.
- Iconic characters in dynamic fighting poses.
- "Versus" motif.
- Professional fighting game cabinet art quality (Capcom / Bandai Namco level).

---

## Quick Reference Command

Resize script + `image_edit` with locked structure prompt + clear versioning = professional results.

This process turned "dropped attachment" problems into reliable, iterative, high-quality themed cabinet artwork.
