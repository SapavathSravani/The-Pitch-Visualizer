"""
The Pitch Visualizer — Narrative-to-Storyboard Service
Segments text into scenes, engineers visual prompts, generates images via AI,
and presents a coherent HTML storyboard.
"""

import os
import sys
import re
import json
import base64
import time
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime
import argparse


# ─────────────────────────────────────────────
# 1.  NARRATIVE SEGMENTATION
# ─────────────────────────────────────────────

def segment_text(text: str) -> list[str]:
    """
    Split narrative text into logical scenes.
    Uses NLTK for accurate sentence tokenization with regex fallback.
    """
    text = text.strip()
    if not text:
        raise ValueError("Input text is empty.")

    try:
        import nltk
        try:
            nltk.data.find("tokenizers/punkt_tab")
        except LookupError:
            print("  [INFO] Downloading NLTK punkt tokenizer...")
            nltk.download("punkt_tab", quiet=True)
            nltk.download("punkt", quiet=True)

        sentences = nltk.sent_tokenize(text)
    except ImportError:
        # Regex fallback: split on sentence-ending punctuation
        sentences = re.split(r'(?<=[.!?])\s+', text)

    # Clean and filter
    sentences = [s.strip() for s in sentences if len(s.strip()) > 10]

    # Merge very short segments (< 6 words) with the next one
    merged = []
    buffer = ""
    for s in sentences:
        combined = (buffer + " " + s).strip() if buffer else s
        if len(combined.split()) < 6 and sentences.index(s) < len(sentences) - 1:
            buffer = combined
        else:
            merged.append(combined)
            buffer = ""
    if buffer:
        merged.append(buffer)

    if len(merged) < 2:
        # Force-split long text by word count chunks (~25 words each)
        words = text.split()
        chunk_size = max(15, len(words) // 3)
        merged = [
            " ".join(words[i:i + chunk_size])
            for i in range(0, len(words), chunk_size)
        ]

    return merged[:8]   # cap at 8 panels


# ─────────────────────────────────────────────
# 2.  PROMPT ENGINEERING  (Claude API)
# ─────────────────────────────────────────────

STYLE_PRESETS = {
    "cinematic":    "cinematic photography, dramatic lighting, 8K ultra-detailed, film still",
    "illustration": "digital illustration, vibrant colors, clean lines, professional artwork",
    "watercolor":   "watercolor painting, soft edges, artistic, hand-painted aesthetic",
    "minimalist":   "minimalist design, clean composition, flat design, geometric shapes",
    "photorealistic":"photorealistic, ultra-high definition, natural lighting, DSLR quality",
    "comic":        "comic book art style, bold outlines, dynamic composition, graphic novel",
}

SYSTEM_PROMPT_ENGINEER = """You are an expert visual prompt engineer for AI image generation models.

Your task: Transform a plain narrative sentence into a vivid, detailed image generation prompt.

Rules:
1. Keep the core meaning of the sentence intact
2. Add rich visual details: lighting, mood, setting, color palette, composition
3. Include a consistent artistic style suffix (provided by user)
4. Output ONLY the enhanced prompt — no preamble, no explanation, no quotes
5. Target length: 40–80 words
6. Avoid text/words/labels in the image description
7. Make it visually stunning and specific"""


def engineer_prompt_claude(sentence: str, style: str, scene_num: int, total: int) -> str:
    """Use Claude API to generate a visually-rich image prompt."""
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return engineer_prompt_heuristic(sentence, style)

    try:
        import urllib.request
        import json

        user_msg = (
            f"Scene {scene_num} of {total} in a business pitch storyboard.\n\n"
            f"Narrative sentence: \"{sentence}\"\n\n"
            f"Artistic style to append: {STYLE_PRESETS.get(style, style)}\n\n"
            f"Generate the enhanced image prompt:"
        )

        payload = json.dumps({
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 200,
            "system": SYSTEM_PROMPT_ENGINEER,
            "messages": [{"role": "user", "content": user_msg}],
        }).encode()

        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=payload,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read())
        return data["content"][0]["text"].strip()

    except Exception as e:
        print(f"  [WARN] Claude prompt engineering failed ({e}). Using heuristic.")
        return engineer_prompt_heuristic(sentence, style)


def engineer_prompt_heuristic(sentence: str, style: str) -> str:
    """
    Rule-based prompt enhancement without any API.
    Adds visual context words, composition cues, and style suffix.
    """
    style_suffix = STYLE_PRESETS.get(style, STYLE_PRESETS["cinematic"])

    # Keyword → visual context mapping
    context_injections = [
        (r"\b(team|people|employees|workers|staff)\b",
         "a diverse team of professionals collaborating in a modern workspace, "),
        (r"\b(customer|client|user)\b",
         "a satisfied customer in a bright retail environment, "),
        (r"\b(growth|increase|rise|revenue|profit|sales)\b",
         "ascending bar charts and upward arrows overlaid on a business cityscape, "),
        (r"\b(problem|challenge|issue|struggle|difficulty)\b",
         "a figure navigating a maze of obstacles under dramatic storm lighting, "),
        (r"\b(solution|solve|answer|fix|resolve)\b",
         "a lightbulb moment, golden light breaking through clouds, eureka atmosphere, "),
        (r"\b(data|analytics|AI|technology|digital|software)\b",
         "holographic data visualizations floating in a sleek tech environment, "),
        (r"\b(global|world|international|worldwide)\b",
         "a glowing world map with interconnected nodes, aerial perspective, "),
        (r"\b(future|innovation|vision|transform)\b",
         "futuristic cityscape with neon accents and soaring architecture, "),
        (r"\b(trust|partnership|collaboration|together)\b",
         "two hands joining in agreement with warm golden-hour light, "),
        (r"\b(success|achieve|accomplish|win|victory)\b",
         "a triumphant figure at the summit of a mountain at sunrise, "),
    ]

    prefix = ""
    for pattern, injection in context_injections:
        if re.search(pattern, sentence, re.IGNORECASE):
            prefix = injection
            break

    # Clean and trim sentence for the prompt core
    core = sentence.rstrip(".!?")
    enhanced = f"{prefix}{core}, {style_suffix}, professional composition, no text"
    return enhanced


def engineer_prompts(segments: list[str], style: str,
                     use_claude: bool = True) -> list[dict]:
    """Engineer prompts for all segments and return scene dicts."""
    scenes = []
    total = len(segments)
    for i, segment in enumerate(segments, 1):
        print(f"  ✏️  Engineering prompt for scene {i}/{total}...")
        if use_claude:
            prompt = engineer_prompt_claude(segment, style, i, total)
        else:
            prompt = engineer_prompt_heuristic(segment, style)

        scenes.append({
            "scene_num":       i,
            "original_text":   segment,
            "engineered_prompt": prompt,
            "image_path":      None,
            "image_b64":       None,
            "status":          "pending",
        })
        time.sleep(0.3)   # rate-limit courtesy pause
    return scenes


# ─────────────────────────────────────────────
# 3.  IMAGE GENERATION
# ─────────────────────────────────────────────

def generate_image_stability(prompt: str, scene_num: int, output_dir: str) -> str | None:
    """Stability AI (Stable Diffusion) — requires STABILITY_API_KEY."""
    api_key = os.getenv("STABILITY_API_KEY")
    if not api_key:
        return None
    try:
        import urllib.request, urllib.parse, json
        url = "https://api.stability.ai/v1/generation/stable-diffusion-xl-1024-v1-0/text-to-image"
        payload = json.dumps({
            "text_prompts": [{"text": prompt, "weight": 1.0},
                             {"text": "blurry, ugly, text, watermark, logo", "weight": -1.0}],
            "cfg_scale":    7,
            "width":        1024,
            "height":       576,
            "samples":      1,
            "steps":        30,
        }).encode()

        req = urllib.request.Request(url, data=payload, headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type":  "application/json",
            "Accept":        "application/json",
        }, method="POST")

        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read())

        img_b64 = data["artifacts"][0]["base64"]
        path = str(Path(output_dir) / f"scene_{scene_num:02d}.png")
        with open(path, "wb") as f:
            f.write(base64.b64decode(img_b64))
        print(f"  🖼️   Scene {scene_num} → Stability AI ✓")
        return path

    except Exception as e:
        print(f"  [WARN] Stability AI failed for scene {scene_num}: {e}")
        return None


def generate_image_dalle(prompt: str, scene_num: int, output_dir: str) -> str | None:
    """OpenAI DALL-E 3 — requires OPENAI_API_KEY."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        import urllib.request, json
        payload = json.dumps({
            "model":   "dall-e-3",
            "prompt":  prompt[:4000],
            "n":       1,
            "size":    "1792x1024",
            "quality": "standard",
        }).encode()

        req = urllib.request.Request(
            "https://api.openai.com/v1/images/generations",
            data=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type":  "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read())

        image_url = data["data"][0]["url"]
        path = str(Path(output_dir) / f"scene_{scene_num:02d}.png")
        urllib.request.urlretrieve(image_url, path)
        print(f"  🖼️   Scene {scene_num} → DALL-E 3 ✓")
        return path

    except Exception as e:
        print(f"  [WARN] DALL-E 3 failed for scene {scene_num}: {e}")
        return None


def generate_placeholder_image(prompt: str, scene_num: int, output_dir: str) -> str:
    """Generate an SVG placeholder when no image API is available."""
    colors = ["#1a1a2e", "#16213e", "#0f3460", "#533483", "#2d6a4f", "#1b4332"]
    color = colors[(scene_num - 1) % len(colors)]
    short_prompt = prompt[:80] + "..." if len(prompt) > 80 else prompt

    # Wrap text
    words = short_prompt.split()
    lines, line = [], []
    for word in words:
        if len(" ".join(line + [word])) > 40:
            lines.append(" ".join(line))
            line = [word]
        else:
            line.append(word)
    if line:
        lines.append(" ".join(line))

    text_elements = "\n".join(
        f'<text x="512" y="{260 + i * 28}" '
        f'font-family="Georgia,serif" font-size="18" '
        f'fill="#e0e0e0" text-anchor="middle">{ln}</text>'
        for i, ln in enumerate(lines[:4])
    )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 576" width="1024" height="576">
  <defs>
    <linearGradient id="bg{scene_num}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" style="stop-color:{color}"/>
      <stop offset="100%" style="stop-color:#0a0a0a"/>
    </linearGradient>
  </defs>
  <rect width="1024" height="576" fill="url(#bg{scene_num})"/>
  <rect x="40" y="40" width="944" height="496" rx="8"
        fill="none" stroke="rgba(255,255,255,0.15)" stroke-width="1"/>
  <text x="512" y="160" font-family="Georgia,serif" font-size="72"
        fill="rgba(255,255,255,0.1)" text-anchor="middle">Scene {scene_num}</text>
  <text x="512" y="220" font-family="Georgia,serif" font-size="22"
        fill="rgba(255,255,255,0.7)" text-anchor="middle" font-style="italic">
    [Image generation not configured]
  </text>
  {text_elements}
  <text x="512" y="520" font-family="monospace" font-size="12"
        fill="rgba(255,255,255,0.3)" text-anchor="middle">
    Prompt: {short_prompt[:60]}
  </text>
</svg>"""

    path = str(Path(output_dir) / f"scene_{scene_num:02d}.svg")
    with open(path, "w") as f:
        f.write(svg)
    print(f"  🖼️   Scene {scene_num} → placeholder (no API key found)")
    return path


def generate_images(scenes: list[dict], output_dir: str) -> list[dict]:
    """Generate images for all scenes, trying APIs in order."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    for scene in scenes:
        n = scene["scene_num"]
        prompt = scene["engineered_prompt"]

        path = (
            generate_image_dalle(prompt, n, output_dir) or
            generate_image_stability(prompt, n, output_dir) or
            generate_placeholder_image(prompt, n, output_dir)
        )

        scene["image_path"] = path
        scene["status"] = "generated"

        # Read as base64 for embedding in HTML
        with open(path, "rb") as f:
            raw = f.read()
        mime = "image/svg+xml" if path.endswith(".svg") else "image/png"
        scene["image_b64"] = f"data:{mime};base64,{base64.b64encode(raw).decode()}"

        time.sleep(0.5)   # be polite to rate limits

    return scenes


# ─────────────────────────────────────────────
# 4.  STORYBOARD HTML RENDERER
# ─────────────────────────────────────────────

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>📽️ The Pitch Visualizer — Storyboard</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400;0,700;1,400&family=Source+Sans+3:wght@300;400;600&display=swap');

  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

  :root {{
    --gold:    #c9a84c;
    --dark:    #0d0d14;
    --card-bg: #13131f;
    --border:  rgba(201,168,76,0.25);
    --text:    #e8e4d9;
    --sub:     #8a8590;
  }}

  body {{
    background: var(--dark);
    color: var(--text);
    font-family: 'Source Sans 3', sans-serif;
    min-height: 100vh;
    padding: 0 0 80px;
  }}

  /* ── Header ─────────────────────────────── */
  header {{
    background: linear-gradient(135deg, #0d0d14 0%, #1a1030 100%);
    border-bottom: 1px solid var(--border);
    padding: 48px 40px 40px;
    text-align: center;
    position: relative;
    overflow: hidden;
  }}
  header::before {{
    content: '';
    position: absolute;
    inset: 0;
    background: radial-gradient(ellipse at 50% 0%, rgba(201,168,76,0.08) 0%, transparent 70%);
    pointer-events: none;
  }}
  header .tag {{
    display: inline-block;
    font-family: 'Source Sans 3', sans-serif;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 3px;
    text-transform: uppercase;
    color: var(--gold);
    border: 1px solid var(--border);
    padding: 5px 16px;
    border-radius: 20px;
    margin-bottom: 20px;
  }}
  h1 {{
    font-family: 'Playfair Display', serif;
    font-size: clamp(28px, 5vw, 56px);
    font-weight: 700;
    line-height: 1.1;
    letter-spacing: -0.5px;
  }}
  h1 span {{ color: var(--gold); font-style: italic; }}
  .meta {{
    margin-top: 16px;
    color: var(--sub);
    font-size: 14px;
    font-weight: 300;
    letter-spacing: 0.5px;
  }}
  .meta strong {{ color: var(--text); font-weight: 400; }}

  /* ── Input Text Block ────────────────────── */
  .input-block {{
    max-width: 860px;
    margin: 40px auto;
    padding: 0 24px;
  }}
  .input-card {{
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 28px 32px;
  }}
  .input-card h2 {{
    font-family: 'Playfair Display', serif;
    font-size: 13px;
    letter-spacing: 2px;
    text-transform: uppercase;
    color: var(--gold);
    margin-bottom: 14px;
  }}
  .input-card p {{
    font-size: 16px;
    line-height: 1.75;
    color: #ccc9bd;
    font-style: italic;
  }}

  /* ── Storyboard Grid ─────────────────────── */
  .storyboard {{
    max-width: 1200px;
    margin: 0 auto;
    padding: 0 24px;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
    gap: 28px;
  }}

  /* ── Panel ───────────────────────────────── */
  .panel {{
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 14px;
    overflow: hidden;
    transition: transform 0.25s ease, box-shadow 0.25s ease;
    animation: fadeUp 0.5s ease both;
  }}
  .panel:hover {{
    transform: translateY(-4px);
    box-shadow: 0 20px 60px rgba(0,0,0,0.5), 0 0 0 1px var(--gold);
  }}

  @keyframes fadeUp {{
    from {{ opacity: 0; transform: translateY(24px); }}
    to   {{ opacity: 1; transform: translateY(0); }}
  }}

  .panel:nth-child(1)  {{ animation-delay: 0.05s; }}
  .panel:nth-child(2)  {{ animation-delay: 0.10s; }}
  .panel:nth-child(3)  {{ animation-delay: 0.15s; }}
  .panel:nth-child(4)  {{ animation-delay: 0.20s; }}
  .panel:nth-child(5)  {{ animation-delay: 0.25s; }}
  .panel:nth-child(6)  {{ animation-delay: 0.30s; }}
  .panel:nth-child(7)  {{ animation-delay: 0.35s; }}
  .panel:nth-child(8)  {{ animation-delay: 0.40s; }}

  .scene-badge {{
    position: absolute;
    top: 12px; left: 12px;
    background: rgba(0,0,0,0.7);
    backdrop-filter: blur(6px);
    border: 1px solid var(--border);
    color: var(--gold);
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 2px;
    text-transform: uppercase;
    padding: 4px 12px;
    border-radius: 20px;
  }}

  .image-wrap {{
    position: relative;
    aspect-ratio: 16/9;
    overflow: hidden;
    background: #0a0a12;
  }}
  .image-wrap img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
    transition: transform 0.4s ease;
  }}
  .panel:hover .image-wrap img {{
    transform: scale(1.03);
  }}

  .panel-body {{
    padding: 22px 24px 24px;
  }}
  .caption {{
    font-family: 'Playfair Display', serif;
    font-size: 16px;
    line-height: 1.6;
    color: var(--text);
    margin-bottom: 16px;
  }}
  .prompt-toggle {{
    cursor: pointer;
    color: var(--gold);
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 1px;
    text-transform: uppercase;
    border: none;
    background: none;
    padding: 0;
    display: flex;
    align-items: center;
    gap: 6px;
    opacity: 0.7;
    transition: opacity 0.2s;
  }}
  .prompt-toggle:hover {{ opacity: 1; }}
  .prompt-box {{
    display: none;
    margin-top: 14px;
    padding: 14px;
    background: rgba(0,0,0,0.3);
    border-left: 2px solid var(--border);
    border-radius: 0 6px 6px 0;
    font-size: 12px;
    line-height: 1.6;
    color: var(--sub);
    font-family: 'Source Sans 3', sans-serif;
  }}
  .prompt-box.open {{ display: block; }}

  /* ── Footer ──────────────────────────────── */
  footer {{
    text-align: center;
    margin-top: 60px;
    color: var(--sub);
    font-size: 13px;
  }}
  footer a {{ color: var(--gold); text-decoration: none; }}

  /* ── Section Heading ─────────────────────── */
  .section-heading {{
    max-width: 1200px;
    margin: 40px auto 24px;
    padding: 0 24px;
    display: flex;
    align-items: center;
    gap: 16px;
  }}
  .section-heading h2 {{
    font-family: 'Playfair Display', serif;
    font-size: 22px;
    color: var(--text);
  }}
  .section-heading .line {{
    flex: 1;
    height: 1px;
    background: var(--border);
  }}
  .section-heading .count {{
    font-size: 13px;
    color: var(--sub);
    font-family: monospace;
  }}
</style>
</head>
<body>

<header>
  <div class="tag">📽️ Pitch Visualizer</div>
  <h1>Your Narrative, <span>Visualized</span></h1>
  <p class="meta">
    <strong>{scene_count} scenes</strong> &nbsp;·&nbsp;
    Style: <strong>{style}</strong> &nbsp;·&nbsp;
    Generated: <strong>{timestamp}</strong>
  </p>
</header>

<div class="input-block">
  <div class="input-card">
    <h2>Source Narrative</h2>
    <p>{input_text}</p>
  </div>
</div>

<div class="section-heading">
  <h2>Storyboard</h2>
  <div class="line"></div>
  <span class="count">{scene_count} panels</span>
</div>

<div class="storyboard">
{panels_html}
</div>

<footer>
  <p>Generated by <strong>The Pitch Visualizer</strong> &nbsp;·&nbsp;
     Powered by Claude + AI Image Generation &nbsp;·&nbsp;
     <a href="https://github.com/your-repo">View Source</a></p>
</footer>

<script>
  function togglePrompt(btn) {{
    const box = btn.nextElementSibling;
    box.classList.toggle('open');
    btn.textContent = box.classList.contains('open')
      ? '▲ Hide engineered prompt'
      : '▼ View engineered prompt';
  }}
</script>
</body>
</html>"""

PANEL_TEMPLATE = """  <div class="panel">
    <div class="image-wrap">
      <span class="scene-badge">Scene {num}</span>
      <img src="{image_src}" alt="Scene {num}: {alt_text}" loading="lazy"/>
    </div>
    <div class="panel-body">
      <p class="caption">{caption}</p>
      <button class="prompt-toggle" onclick="togglePrompt(this)">▼ View engineered prompt</button>
      <div class="prompt-box">{prompt}</div>
    </div>
  </div>"""


def render_storyboard(scenes: list[dict], input_text: str,
                      style: str, output_path: str):
    """Render the final HTML storyboard file."""
    panels_html = "\n".join(
        PANEL_TEMPLATE.format(
            num=s["scene_num"],
            image_src=s["image_b64"] or "",
            alt_text=s["original_text"][:60].replace('"', "'"),
            caption=s["original_text"],
            prompt=s["engineered_prompt"],
        )
        for s in scenes
    )

    html = HTML_TEMPLATE.format(
        scene_count=len(scenes),
        style=style.capitalize(),
        timestamp=datetime.now().strftime("%B %d, %Y at %H:%M"),
        input_text=input_text,
        panels_html=panels_html,
    )

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"\n  ✅  Storyboard saved → {output_path}")


# ─────────────────────────────────────────────
# 5.  FLASK WEB APP  (Bonus)
# ─────────────────────────────────────────────

def create_flask_app():
    """Create and return the Flask web application."""
    from flask import Flask, request, jsonify, render_template_string

    app = Flask(__name__)

    WEB_UI = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>The Pitch Visualizer</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,700;1,400&family=Source+Sans+3:wght@300;400;600&display=swap');
  *,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
  :root{--gold:#c9a84c;--dark:#0d0d14;--card:#13131f;--border:rgba(201,168,76,0.25);--text:#e8e4d9}
  body{background:var(--dark);color:var(--text);font-family:'Source Sans 3',sans-serif;min-height:100vh;display:flex;flex-direction:column;align-items:center;padding:60px 24px}
  header{text-align:center;margin-bottom:48px}
  .tag{display:inline-block;font-size:11px;font-weight:600;letter-spacing:3px;text-transform:uppercase;color:var(--gold);border:1px solid var(--border);padding:5px 16px;border-radius:20px;margin-bottom:20px}
  h1{font-family:'Playfair Display',serif;font-size:clamp(28px,5vw,52px);line-height:1.1}
  h1 span{color:var(--gold);font-style:italic}
  .sub{margin-top:12px;color:#8a8590;font-size:15px}
  .form-card{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:36px;width:100%;max-width:700px}
  label{font-size:12px;font-weight:600;letter-spacing:2px;text-transform:uppercase;color:var(--gold);display:block;margin-bottom:10px}
  textarea{width:100%;background:#0a0a12;border:1px solid var(--border);border-radius:8px;color:var(--text);font-family:'Source Sans 3',sans-serif;font-size:15px;line-height:1.6;padding:16px;resize:vertical;min-height:140px;outline:none;transition:border-color 0.2s}
  textarea:focus{border-color:var(--gold)}
  select{width:100%;background:#0a0a12;border:1px solid var(--border);border-radius:8px;color:var(--text);font-family:'Source Sans 3',sans-serif;font-size:14px;padding:12px 14px;outline:none;margin-bottom:24px;cursor:pointer}
  .row{display:flex;gap:16px;margin:16px 0}
  .row>*{flex:1}
  button[type=submit]{width:100%;background:var(--gold);color:#0d0d14;border:none;border-radius:8px;font-family:'Source Sans 3',sans-serif;font-size:15px;font-weight:700;letter-spacing:1px;padding:16px;cursor:pointer;transition:opacity 0.2s,transform 0.1s}
  button[type=submit]:hover{opacity:0.9;transform:translateY(-1px)}
  button[type=submit]:disabled{opacity:0.5;cursor:not-allowed;transform:none}
  #status{margin-top:24px;text-align:center;color:#8a8590;font-size:14px;min-height:24px}
  .spinner{display:inline-block;width:16px;height:16px;border:2px solid var(--border);border-top-color:var(--gold);border-radius:50%;animation:spin 0.8s linear infinite;margin-right:8px;vertical-align:middle}
  @keyframes spin{to{transform:rotate(360deg)}}
  #result{margin-top:24px;width:100%;max-width:700px}
  .open-btn{display:inline-block;margin-top:16px;padding:12px 28px;background:transparent;border:1px solid var(--gold);color:var(--gold);border-radius:8px;text-decoration:none;font-size:14px;font-weight:600;letter-spacing:1px;transition:background 0.2s,color 0.2s}
  .open-btn:hover{background:var(--gold);color:#0d0d14}
</style>
</head>
<body>
<header>
  <div class="tag">📽️ AI-Powered</div>
  <h1>The <span>Pitch Visualizer</span></h1>
  <p class="sub">Turn narrative text into a stunning visual storyboard</p>
</header>

<div class="form-card">
  <label for="text">Your Narrative</label>
  <textarea id="text" placeholder="Paste your pitch narrative here... (3–8 sentences work best)"
>Our client, a mid-sized logistics company, was struggling with inefficient route planning that cost them $2M annually. We introduced our AI-powered optimization platform in Q1. Within 90 days, their delivery efficiency improved by 34% and fuel costs dropped by 22%. The operations team reported saving 15 hours of manual planning work every week. Today, they have expanded our platform to three additional regions and are projecting $5M in savings by year-end.</textarea>

  <div class="row" style="margin-top:20px">
    <div>
      <label for="style">Visual Style</label>
      <select id="style">
        <option value="cinematic">🎬 Cinematic</option>
        <option value="illustration">🎨 Illustration</option>
        <option value="photorealistic">📷 Photorealistic</option>
        <option value="watercolor">🖌️ Watercolor</option>
        <option value="comic">💥 Comic Book</option>
        <option value="minimalist">⬛ Minimalist</option>
      </select>
    </div>
  </div>

  <button type="submit" id="generate-btn" onclick="generate()">
    ✨ Generate Storyboard
  </button>
  <div id="status"></div>
</div>

<div id="result"></div>

<script>
async function generate() {
  const text = document.getElementById('text').value.trim();
  const style = document.getElementById('style').value;
  const btn = document.getElementById('generate-btn');
  const status = document.getElementById('status');
  const result = document.getElementById('result');

  if (!text) { status.textContent = '⚠️ Please enter some text first.'; return; }

  btn.disabled = true;
  status.innerHTML = '<span class="spinner"></span> Analyzing narrative and engineering prompts...';
  result.innerHTML = '';

  try {
    const resp = await fetch('/generate', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({text, style})
    });
    const data = await resp.json();

    if (data.error) {
      status.textContent = '❌ ' + data.error;
    } else {
      status.innerHTML = `✅ Generated <strong>${data.scene_count} scenes</strong> in ${data.elapsed}s`;
      result.innerHTML = `
        <a class="open-btn" href="${data.storyboard_url}" target="_blank">
          🖼️ Open Full Storyboard
        </a>`;
    }
  } catch(e) {
    status.textContent = '❌ Network error: ' + e.message;
  } finally {
    btn.disabled = false;
  }
}
</script>
</body>
</html>"""

    @app.route("/")
    def index():
        return render_template_string(WEB_UI)

    @app.route("/generate", methods=["POST"])
    def generate():
        import time
        t0 = time.time()
        try:
            data = request.get_json()
            text  = data.get("text", "").strip()
            style = data.get("style", "cinematic")

            if not text:
                return jsonify({"error": "No text provided"}), 400

            output_dir = Path("output_storyboards")
            output_dir.mkdir(exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")

            segments = segment_text(text)
            scenes   = engineer_prompts(segments, style, use_claude=True)
            scenes   = generate_images(scenes, str(output_dir / f"run_{ts}"))

            html_path = str(output_dir / f"storyboard_{ts}.html")
            render_storyboard(scenes, text, style, html_path)

            elapsed = round(time.time() - t0, 1)
            return jsonify({
                "scene_count":    len(scenes),
                "storyboard_url": f"/storyboard/{Path(html_path).name}",
                "elapsed":        elapsed,
            })
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route("/storyboard/<filename>")
    def serve_storyboard(filename):
        from flask import send_from_directory
        return send_from_directory("output_storyboards", filename)

    return app


# ─────────────────────────────────────────────
# 6.  CLI ENTRY POINT
# ─────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(
        description="The Pitch Visualizer — Narrative to AI Storyboard",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python pitch_visualizer.py "Our product helped companies reduce costs by 40%..."
  python pitch_visualizer.py --style illustration --output my_storyboard.html
  python pitch_visualizer.py --web          # Launch web interface on :5000
  python pitch_visualizer.py --demo         # Run with built-in demo text
        """,
    )
    parser.add_argument("text", nargs="?", help="Narrative text (wrap in quotes)")
    parser.add_argument("--style", choices=list(STYLE_PRESETS.keys()),
                        default="cinematic", help="Visual style preset")
    parser.add_argument("--output", default="storyboard.html",
                        help="Output HTML file path (default: storyboard.html)")
    parser.add_argument("--images-dir", default="./storyboard_images",
                        help="Directory for generated images")
    parser.add_argument("--no-claude", action="store_true",
                        help="Disable Claude prompt engineering (use heuristics)")
    parser.add_argument("--web", action="store_true",
                        help="Launch Flask web interface")
    parser.add_argument("--port", type=int, default=5000,
                        help="Port for web interface (default: 5000)")
    parser.add_argument("--demo", action="store_true",
                        help="Run with built-in demo narrative")
    parser.add_argument("--json-report", action="store_true",
                        help="Save JSON pipeline report alongside HTML")
    return parser.parse_args()


DEMO_TEXT = (
    "Our client, a mid-sized logistics company, was struggling with inefficient "
    "route planning that was costing them over $2 million annually in wasted fuel "
    "and overtime. We introduced our AI-powered optimization platform in the first quarter. "
    "Within 90 days, their on-time delivery rate improved by 34% and fuel costs dropped "
    "by 22%. The operations team reported saving 15 hours of manual planning work every single week. "
    "Today, they have expanded our platform to three additional regions and are projecting "
    "$5 million in total savings by year-end."
)


def run_cli(args):
    text = DEMO_TEXT if args.demo else (args.text or "").strip()

    if not text:
        text = input("\n  📝 Enter your narrative text:\n  > ").strip()
    if not text:
        print("  [ERROR] No text provided.")
        sys.exit(1)

    print(f"\n{'═'*60}")
    print("  📽️  THE PITCH VISUALIZER")
    print(f"{'═'*60}")
    print(f"  Style  : {args.style}")
    print(f"  Output : {args.output}")
    print(f"{'═'*60}\n")

    # Step 1: Segment
    print("  📖  Segmenting narrative...")
    segments = segment_text(text)
    print(f"  ✓   Found {len(segments)} scenes\n")

    # Step 2: Engineer Prompts
    print("  🧠  Engineering visual prompts...")
    scenes = engineer_prompts(segments, args.style,
                              use_claude=not args.no_claude)
    print()

    # Step 3: Generate Images
    print("  🎨  Generating images...")
    scenes = generate_images(scenes, args.images_dir)
    print()

    # Step 4: Render HTML
    print("  🖥️   Rendering storyboard HTML...")
    render_storyboard(scenes, text, args.style, args.output)

    # Optional JSON report
    if args.json_report:
        report_path = args.output.replace(".html", "_report.json")
        report = {
            "input_text": text,
            "style":      args.style,
            "scenes":     [
                {k: v for k, v in s.items() if k != "image_b64"}
                for s in scenes
            ],
        }
        with open(report_path, "w") as f:
            json.dump(report, f, indent=2)
        print(f"  📋  JSON report → {report_path}")

    print(f"\n{'═'*60}")
    print(f"  🎉  Done!  Open your storyboard:")
    print(f"      {Path(args.output).resolve()}")
    print(f"{'═'*60}\n")


def main():
    args = parse_args()

    if args.web:
        try:
            app = create_flask_app()
            print(f"\n  🌐  Pitch Visualizer Web UI → http://localhost:{args.port}")
            print("  Press Ctrl+C to stop.\n")
            app.run(host="0.0.0.0", port=args.port, debug=False)
        except ImportError:
            print("  [ERROR] Flask not installed. Run: pip install flask")
            sys.exit(1)
    else:
        run_cli(args)


if __name__ == "__main__":
    main()
