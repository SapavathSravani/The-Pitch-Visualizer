# The-Pitch-Visualizer
# The Pitch Visualizer

**Narrative-to-Storyboard AI Service** — deconstructs a sales pitch or customer success story into scenes, engineers rich visual prompts using Claude, generates images via AI APIs, and presents a polished interactive HTML storyboard.

---

## Project Description

The Pitch Visualizer is a Python service that:

* Accepts a block of narrative text (3–8 sentences)
* Segments it into logical scenes using NLTK sentence tokenization
* Engineers visually rich image generation prompts via Claude's API (with heuristic fallback)
* Generates a unique AI image per scene (DALL-E 3 → Stability AI → SVG placeholder, in priority order)
* Renders a polished, self-contained HTML storyboard with captions, prompt viewer, and hover animations

**Bonus:** Web Interface — Flask UI with live generation and embedded storyboard viewer

---

## Architecture Overview

```id="p8z2ka"
Narrative Text
      │
      ▼
┌───────────────────┐
│ Narrative Segmenter│  NLTK punkt tokenizer → logical scene list
└────────┬──────────┘
         │  [scene_1, scene_2, scene_3, ...]
         ▼
┌───────────────────┐
│ Prompt Engineer   │  Claude API (primary)  ← ANTHROPIC_API_KEY
│ (LLM-Powered)     │  Heuristic rules (fallback)
└────────┬──────────┘
         │  [enhanced_prompt_1, enhanced_prompt_2, ...]
         ▼
┌───────────────────┐
│ Image Generator   │  DALL-E 3       ← OPENAI_API_KEY
│  (Multi-API)      │  Stability AI   ← STABILITY_API_KEY
│                   │  SVG Placeholder (no key needed)
└────────┬──────────┘
         │  [image_1.png, image_2.png, ...]
         ▼
┌───────────────────┐
│ HTML Renderer     │  Storyboard with captions, prompt viewer,
│                   │  hover animations, base64-embedded images
└────────┬──────────┘
         │
         ▼
    storyboard.html   (self-contained, no server needed)
```

---

## Prompt Engineering Methodology

Base sentence → Claude API with specialized system prompt:

```id="k1m8xu"
System: "You are an expert visual prompt engineer for AI image generation.
Transform a plain narrative sentence into a vivid, detailed image generation prompt.
Add rich visual details: lighting, mood, setting, color palette, composition.
Include a consistent artistic style suffix. Output ONLY the enhanced prompt."

User: "Scene 2 of 5 in a business pitch storyboard.
Narrative sentence: 'Their delivery efficiency improved by 34%.'
Artistic style: cinematic photography, dramatic lighting, 8K ultra-detailed, film still
Generate the enhanced image prompt:"
```

### Example Transformation

| Input Type | Content                                                                                                                                                                                                                                                                                 |
| ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Original   | `Their delivery efficiency improved by 34%.`                                                                                                                                                                                                                                            |
| Engineered | `A fleet of delivery trucks racing along a gleaming highway at golden hour, efficiency metrics overlaid in holographic blue, dramatic side lighting emphasizing motion and speed, aerial tracking shot, cinematic photography, 8K ultra-detailed, film still, professional composition` |

### Heuristic Fallback

When no API key is provided:

* Uses 15 keyword-to-visual-context mappings
* Injects scene-appropriate imagery

  * Example:

    * "growth" → ascending charts over a cityscape
    * "team" → diverse professionals in a modern workspace

---

## Visual Style Presets

| Style          | Prompt Suffix                                                           |
| -------------- | ----------------------------------------------------------------------- |
| Cinematic      | cinematic photography, dramatic lighting, 8K ultra-detailed, film still |
| Illustration   | digital illustration, vibrant colors, clean lines, professional artwork |
| Watercolor     | watercolor painting, soft edges, artistic, hand-painted aesthetic       |
| Minimalist     | minimalist design, clean composition, flat design, geometric shapes     |
| Photorealistic | photorealistic, ultra-high definition, natural lighting, DSLR quality   |
| Comic          | comic book art style, bold outlines, dynamic composition, graphic novel |

Style keywords are appended to every scene prompt, ensuring visual consistency across all panels.

---

## Setup & Installation

### Prerequisites

* Python 3.9+
* pip

### Step 1 — Clone & Enter the Project

```bash id="h3z8rq"
git clone <your-repo-url>
cd challenge2_pitch_visualizer
```

### Step 2 — Create Virtual Environment

```bash id="7y1nvs"
python -m venv venv

# macOS/Linux
source venv/bin/activate

# Windows
venv\Scripts\activate
```

### Step 3 — Install Dependencies

```bash id="r4j9pq"
pip install -r requirements.txt
```

### Step 4 — Set API Keys

| Feature                | Key Variable      | Purpose                      |
| ---------------------- | ----------------- | ---------------------------- |
| LLM Prompt Engineering | ANTHROPIC_API_KEY | Claude prompt refinement     |
| DALL-E 3 Images        | OPENAI_API_KEY    | Best image quality           |
| Stability AI Images    | STABILITY_API_KEY | Alternative image generation |

```bash id="x6pl2c"
# macOS/Linux
export ANTHROPIC_API_KEY="sk-ant-..."
export OPENAI_API_KEY="sk-..."
export STABILITY_API_KEY="sk-..."

# Windows
set ANTHROPIC_API_KEY=sk-ant-...
set OPENAI_API_KEY=sk-...
```

**No API keys?**
The app still works end-to-end — Claude falls back to heuristic prompt engineering, and images are generated as styled SVG placeholders.

---

## Usage

### CLI — Basic

```bash id="a2m7kd"
python pitch_visualizer.py "Your narrative text here..."
```

### CLI — With Options

```bash id="z5q1wt"
# Custom style
python pitch_visualizer.py "Our AI platform cut costs by 40%..." --style illustration

# Custom output path
python pitch_visualizer.py "Story..." --output ./my_pitch/storyboard.html

# Skip Claude (use heuristics only)
python pitch_visualizer.py "Story..." --no-claude

# Also save JSON report
python pitch_visualizer.py "Story..." --json-report

# Run built-in demo (no text required)
python pitch_visualizer.py --demo
```

### Web Interface (Bonus)

```bash id="v8n3le"
python pitch_visualizer.py --web
# Open http://localhost:5000 in your browser
```

### Show All Options

```bash id="u4c9yb"
python pitch_visualizer.py --help
```

---

## Sample CLI Output

```id="t6r8op"
════════════════════════════════════════════════════════════
  THE PITCH VISUALIZER
════════════════════════════════════════════════════════════
  Style  : cinematic
  Output : storyboard.html
════════════════════════════════════════════════════════════

  Segmenting narrative...
  ✓ Found 5 scenes

  Engineering visual prompts...
  Engineering prompt for scene 1/5...
  Engineering prompt for scene 2/5...

  Generating images...
  Scene 1 → DALL-E 3 ✓
  Scene 2 → DALL-E 3 ✓

  Rendering storyboard HTML...
  Storyboard saved → storyboard.html

════════════════════════════════════════════════════════════
  Done! Open your storyboard:
  /home/user/project/storyboard.html
════════════════════════════════════════════════════════════
```

---

## Bonus Features Implemented

* Visual Consistency — style keywords ensure a uniform aesthetic
* User-Selectable Styles — 6 presets via CLI and web UI
* LLM-Powered Prompt Refinement — Claude API integration
* Dynamic Web UI — Flask-based live generation interface
* Self-contained HTML — base64-embedded images
* Multi-API Fallback — DALL-E 3 → Stability AI → SVG
* Collapsible Prompt Viewer — per-panel prompt inspection
* JSON Report — full pipeline export

---

## File Structure

```id="e1k9mz"
challenge2_pitch_visualizer/
├── pitch_visualizer.py
├── requirements.txt
├── README.md
├── storyboard.html
├── output_storyboards/
└── storyboard_images/
```

---

## Design Choices

### Why Claude for Prompt Engineering?

A raw sentence like "costs dropped by 22%" produces weak image prompts. Claude translates narrative intent into rich visual language (lighting, composition, mood), resulting in meaningful and brand-aligned imagery. The structured system prompt ensures consistency in output.

### Why Base64-Embed Images in HTML?

A single `.html` file is fully portable. Users can open it without a server, and assets remain intact across environments.

### Why Three-tier Image Fallback?

Not all users will provide API keys. The SVG fallback ensures the pipeline remains functional and visually demonstrative without external dependencies.

### Why Append Style Keywords to Every Prompt?

This ensures consistent visual identity across all scenes. More advanced techniques (e.g., character consistency via ControlNet) are outside the scope of this implementation.

---

## License

MIT
