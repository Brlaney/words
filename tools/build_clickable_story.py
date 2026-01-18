from __future__ import annotations

import argparse
import os
import json
from html import escape as html_escape
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Tuple


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = REPO_ROOT / "story_english_spanish_combined.md"
DEFAULT_AUDIO = REPO_ROOT / "story_spanish.mp3"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "story_player" / "story_001"
DEFAULT_PAD_MS = 75

ENES_HEADER_RE = re.compile(r"^##\s*\d+\.\s*En[- ]?Es\s*:?\s*$", re.IGNORECASE)
ANY_HEADER_RE = re.compile(r"^##\s*\d+\.\s*")
EN_PREFIX_RE = re.compile(r"^\s*EN\s*:\s*(.*)$", re.IGNORECASE)
ES_PREFIX_RE = re.compile(r"^\s*ES\s*:\s*(.*)$", re.IGNORECASE)

SPANISH_MARKERS = {
    "de",
    "la",
    "que",
    "el",
    "en",
    "y",
    "a",
    "los",
    "se",
    "del",
    "las",
    "por",
    "un",
    "para",
    "con",
    "no",
    "una",
    "su",
    "al",
    "lo",
    "como",
    "mas",
    "pero",
    "sus",
    "le",
    "ya",
    "o",
    "este",
    "si",
    "porque",
    "esta",
    "entre",
    "cuando",
    "muy",
    "sin",
    "sobre",
    "tambien",
    "me",
    "hasta",
    "hay",
    "donde",
    "quien",
    "desde",
    "todo",
    "nos",
    "durante",
    "todos",
    "uno",
    "les",
    "ni",
    "contra",
    "otros",
    "ese",
    "eso",
    "fue",
    "era",
    "eso",
    "ese",
    "esa",
    "esto",
}

ENGLISH_MARKERS = {
    "the",
    "and",
    "to",
    "of",
    "a",
    "in",
    "that",
    "is",
    "was",
    "he",
    "for",
    "it",
    "with",
    "as",
    "his",
    "on",
    "be",
    "at",
    "by",
    "i",
    "this",
    "had",
    "not",
    "they",
    "from",
    "or",
    "an",
    "but",
    "we",
    "you",
    "their",
    "were",
    "are",
    "have",
    "has",
    "my",
    "our",
}

SPANISH_CHARS = set("\u00e1\u00e9\u00ed\u00f3\u00fa\u00f1\u00fc\u00bf\u00a1\u00c1\u00c9\u00cd\u00d3\u00da\u00d1\u00dc")


def extract_combined_section(md_text: str) -> Tuple[list[str], int, bool]:
    lines = md_text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if ENES_HEADER_RE.match(line.strip()):
            start = i + 1
            break

    if start is None:
        return lines, 0, False

    end = len(lines)
    for j in range(start, len(lines)):
        if ANY_HEADER_RE.match(lines[j].strip()):
            end = j
            break

    return lines[start:end], start, True


def is_separator_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    if stripped.startswith("#"):
        return True
    if re.match(r"^-{3,}\s*\w*\s*$", stripped):
        return True
    return False


def normalize_line(line: str) -> str:
    cleaned = line.strip()
    if not cleaned:
        return ""
    cleaned = re.sub(r"`([^`]*)`", r"\1", cleaned)
    cleaned = cleaned.replace("**", "").replace("*", "")
    cleaned = re.sub(r"^\s*[-*]\s+", "", cleaned)
    cleaned = re.sub(r"^\s*>\s+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def split_paragraphs(lines: Iterable[str]) -> list[Tuple[int, list[str]]]:
    paragraphs: list[Tuple[int, list[str]]] = []
    current: list[str] = []
    start_idx: int | None = None
    for idx, line in enumerate(lines):
        if is_separator_line(line):
            if current:
                paragraphs.append((start_idx if start_idx is not None else idx, current))
                current = []
                start_idx = None
            continue
        if start_idx is None:
            start_idx = idx
        current.append(line)
    if current:
        paragraphs.append((start_idx if start_idx is not None else 0, current))
    return paragraphs


def join_lines(lines: Iterable[str]) -> str:
    text = " ".join([line.strip() for line in lines if line.strip()])
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_prefixed(lines: list[str]) -> Tuple[str, str]:
    english_lines: list[str] = []
    spanish_lines: list[str] = []
    unknown_lines: list[str] = []
    current = None
    for raw in lines:
        line = normalize_line(raw)
        if not line:
            continue
        en_match = EN_PREFIX_RE.match(line)
        es_match = ES_PREFIX_RE.match(line)
        if en_match:
            current = "en"
            content = en_match.group(1).strip()
            if content:
                english_lines.append(content)
            continue
        if es_match:
            current = "es"
            content = es_match.group(1).strip()
            if content:
                spanish_lines.append(content)
            continue
        if current == "en":
            english_lines.append(line)
        elif current == "es":
            spanish_lines.append(line)
        else:
            unknown_lines.append(line)

    english = join_lines(english_lines)
    spanish = join_lines(spanish_lines)
    unknown = join_lines(unknown_lines)

    if not english and not spanish and unknown:
        return unknown, ""
    if not english and unknown:
        english = unknown
    elif not spanish and unknown:
        spanish = unknown

    return english, spanish


def line_language_scores(line: str) -> Tuple[int, int]:
    words = re.findall(r"[A-Za-zÀ-ÿ']+", line.lower())
    en_score = sum(1 for word in words if word in ENGLISH_MARKERS)
    es_score = sum(1 for word in words if word in SPANISH_MARKERS)
    if any(ch in SPANISH_CHARS for ch in line):
        es_score += 2
    if "¿" in line or "¡" in line:
        es_score += 2
    return en_score, es_score


def split_by_language(lines: list[str]) -> Tuple[str, str]:
    if len(lines) == 1:
        return join_lines(lines), ""
    if len(lines) == 2:
        return join_lines([lines[0]]), join_lines([lines[1]])

    scores = [line_language_scores(line) for line in lines]
    best_idx = None
    best_score = None
    for idx in range(1, len(lines)):
        en_before = sum(score[0] for score in scores[:idx])
        es_before = sum(score[1] for score in scores[:idx])
        en_after = sum(score[0] for score in scores[idx:])
        es_after = sum(score[1] for score in scores[idx:])
        score = (en_before - es_before) + (es_after - en_after)
        if best_score is None or score > best_score:
            best_score = score
            best_idx = idx

    if best_idx is None or (best_score is not None and best_score <= 0):
        best_idx = max(1, len(lines) // 2)

    english = join_lines(lines[:best_idx])
    spanish = join_lines(lines[best_idx:])
    return english, spanish


def parse_segment_lines(lines: list[str]) -> Tuple[str, str]:
    cleaned = [normalize_line(line) for line in lines]
    cleaned = [line for line in cleaned if line]
    if not cleaned:
        return "", ""
    if any(EN_PREFIX_RE.match(line) or ES_PREFIX_RE.match(line) for line in cleaned):
        return parse_prefixed(cleaned)
    if len(cleaned) == 1:
        return cleaned[0], ""
    if len(cleaned) == 2:
        return cleaned[0], cleaned[1]
    return split_by_language(cleaned)


def build_segments(md_text: str) -> Tuple[list[dict], bool, int]:
    section_lines, section_start, used_combined = extract_combined_section(md_text)
    paragraphs = split_paragraphs(section_lines)
    segments: list[dict] = []
    for paragraph_index, (line_idx, para_lines) in enumerate(paragraphs):
        english, spanish = parse_segment_lines(para_lines)
        if not english and not spanish:
            continue
        segment_id = f"seg_{len(segments) + 1:04d}"
        segments.append(
            {
                "id": segment_id,
                "english": english,
                "spanish": spanish,
                "paragraph_index": len(segments),
                "line_index": section_start + line_idx,
                "start_ms": 0,
                "end_ms": 0,
            }
        )
    return segments, used_combined, section_start


def try_ffprobe_duration(audio_path: Path) -> float | None:
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nk=1:nw=1",
                str(audio_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None

    if result.returncode != 0:
        return None
    output = result.stdout.strip()
    try:
        return float(output)
    except ValueError:
        return None


def try_pydub_duration(audio_path: Path) -> float | None:
    try:
        from pydub import AudioSegment
    except Exception:
        return None
    try:
        audio = AudioSegment.from_file(audio_path)
    except Exception:
        return None
    return audio.duration_seconds


def try_mutagen_duration(audio_path: Path) -> float | None:
    try:
        import mutagen
    except Exception:
        return None
    try:
        audio = mutagen.File(str(audio_path))
    except Exception:
        return None
    if audio is None or not hasattr(audio, "info"):
        return None
    length = getattr(audio.info, "length", None)
    if length is None:
        return None
    return float(length)


def get_audio_duration_ms(audio_path: Path) -> int:
    duration = try_ffprobe_duration(audio_path)
    if duration is None:
        duration = try_pydub_duration(audio_path)
    if duration is None:
        duration = try_mutagen_duration(audio_path)
    if duration is None:
        raise RuntimeError(
            "Could not determine audio duration. Install ffprobe (ffmpeg) or mutagen."
        )
    return int(round(duration * 1000))


def allocate_timings(segments: list[dict], duration_ms: int, pad_ms: int) -> None:
    if not segments:
        return

    segment_count = len(segments)
    total_pad = pad_ms * (segment_count - 1) if segment_count > 1 else 0
    if total_pad >= duration_ms:
        pad_ms = 0
        total_pad = 0

    available_ms = max(duration_ms - total_pad, 0)

    weights = []
    for seg in segments:
        weight_text = seg["spanish"] or seg["english"]
        weight = len(weight_text.strip()) if weight_text else 1
        weights.append(max(weight, 1))

    total_weight = sum(weights) if weights else 1
    durations = [(available_ms * weight) / total_weight for weight in weights]

    current = 0.0
    for seg, seg_duration in zip(segments, durations):
        start = current
        end = start + seg_duration
        seg["start_ms"] = int(round(start))
        seg["end_ms"] = int(round(end))
        current = end + pad_ms

    segments[-1]["end_ms"] = max(segments[-1]["start_ms"], duration_ms)


def coerce_ms(value: object, assume_ms: bool = False) -> int | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if assume_ms:
            return int(round(value))
        if value < 1000:
            return int(round(value * 1000))
        return int(round(value))
    try:
        as_float = float(value)
    except (TypeError, ValueError):
        return None
    if assume_ms:
        return int(round(as_float))
    if as_float < 1000:
        return int(round(as_float * 1000))
    return int(round(as_float))


def extract_alignment_entries(data: object) -> list[dict]:
    if isinstance(data, dict):
        if "segments" in data and isinstance(data["segments"], list):
            return [entry for entry in data["segments"] if isinstance(entry, dict)]
    if isinstance(data, list):
        return [entry for entry in data if isinstance(entry, dict)]
    return []


def apply_alignment(segments: list[dict], alignment_path: Path) -> bool:
    if not alignment_path.exists():
        return False
    try:
        payload = json.loads(alignment_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    entries = extract_alignment_entries(payload)
    if not entries:
        return False

    updated = False
    if all("id" in entry for entry in entries):
        entry_map = {entry["id"]: entry for entry in entries}
        for seg in segments:
            entry = entry_map.get(seg["id"])
            if not entry:
                continue
            if "start_ms" in entry or "end_ms" in entry:
                start_ms = coerce_ms(entry.get("start_ms"), assume_ms=True)
                end_ms = coerce_ms(entry.get("end_ms"), assume_ms=True)
            else:
                start_ms = coerce_ms(entry.get("start"))
                end_ms = coerce_ms(entry.get("end"))
            if start_ms is None or end_ms is None:
                continue
            seg["start_ms"] = start_ms
            seg["end_ms"] = end_ms
            updated = True
    else:
        for seg, entry in zip(segments, entries):
            if "start_ms" in entry or "end_ms" in entry:
                start_ms = coerce_ms(entry.get("start_ms"), assume_ms=True)
                end_ms = coerce_ms(entry.get("end_ms"), assume_ms=True)
            else:
                start_ms = coerce_ms(entry.get("start"))
                end_ms = coerce_ms(entry.get("end"))
            if start_ms is None or end_ms is None:
                continue
            seg["start_ms"] = start_ms
            seg["end_ms"] = end_ms
            updated = True
    return updated


def extract_title(md_text: str) -> str:
    for line in md_text.splitlines():
        if line.strip().startswith("# "):
            return line.strip().lstrip("#").strip()
    return "Story Player"


def build_html(title: str, audio_rel_path: str, data_json: str) -> str:
    safe_title = html_escape(title)
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{safe_title}</title>
    <style>
      :root {{
        color-scheme: light;
        --ink: #111111;
        --muted: #2d2d2d;
        --card: #ffffff;
        --card-border: #c9b89a;
        --accent: #16324f;
        --accent-soft: #f2e2c2;
        --active-bg: #ffe2a6;
        --active-border: #16324f;
        --focus: #0b4f6c;
        --shadow: rgba(17, 17, 17, 0.18);
      }}

      * {{
        box-sizing: border-box;
      }}

      body {{
        margin: 0;
        font-family: "Palatino Linotype", "Book Antiqua", Palatino, "Times New Roman", serif;
        color: var(--ink);
        background:
          radial-gradient(40rem 32rem at 12% 8%, rgba(255, 206, 128, 0.2), transparent 60%),
          radial-gradient(30rem 28rem at 88% 6%, rgba(19, 64, 85, 0.12), transparent 65%),
          linear-gradient(125deg, #fffaf2 0%, #f5efe4 55%, #fefdf9 100%);
        min-height: 100vh;
      }}

      .page {{
        max-width: 980px;
        margin: 0 auto;
        padding: 32px 24px 72px;
      }}

      header {{
        display: flex;
        flex-wrap: wrap;
        gap: 16px;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 28px;
        animation: fadeIn 550ms ease-out both;
      }}

      h1 {{
        font-family: "Gill Sans", "Trebuchet MS", "Century Gothic", sans-serif;
        font-size: clamp(1.6rem, 2.4vw, 2.4rem);
        letter-spacing: 0.02em;
        margin: 0 0 6px;
      }}

      .subtitle {{
        margin: 0;
        color: var(--muted);
        font-size: 0.98rem;
      }}

      .controls {{
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
        align-items: center;
      }}

      .controls button,
      .controls select {{
        font-family: "Gill Sans", "Trebuchet MS", "Century Gothic", sans-serif;
        font-size: 0.95rem;
        padding: 8px 14px;
        border-radius: 999px;
        border: 1px solid var(--card-border);
        background: #fffdf6;
        color: var(--ink);
        box-shadow: 0 6px 16px rgba(27, 27, 27, 0.08);
        cursor: pointer;
        transition: transform 120ms ease, box-shadow 120ms ease;
      }}

      .controls button.is-active {{
        background: var(--active-bg);
        border-color: var(--active-border);
      }}

      .controls button:hover,
      .controls select:hover {{
        transform: translateY(-1px);
        box-shadow: 0 8px 18px rgba(27, 27, 27, 0.14);
      }}

      .controls button:focus-visible,
      .controls select:focus-visible {{
        outline: 3px solid var(--focus);
        outline-offset: 2px;
      }}

      .toggle {{
        display: flex;
        align-items: center;
        gap: 6px;
        font-family: "Gill Sans", "Trebuchet MS", "Century Gothic", sans-serif;
        color: var(--muted);
        font-size: 0.92rem;
      }}

      .segments {{
        display: flex;
        flex-direction: column;
        gap: 14px;
      }}

      .segment {{
        text-align: left;
        width: 100%;
        border-radius: 18px;
        padding: 16px 18px;
        border: 1px solid var(--card-border);
        background: var(--card);
        color: var(--ink);
        box-shadow: 0 12px 24px var(--shadow);
        cursor: pointer;
        transition: transform 120ms ease, box-shadow 120ms ease, border-color 120ms ease;
        opacity: 1;
        transform: translateY(0);
      }}

      .segment:hover {{
        transform: translateY(-2px);
        box-shadow: 0 16px 28px rgba(27, 27, 27, 0.16);
        border-color: #d9bf9c;
      }}

      .segment:focus-visible {{
        outline: 3px solid var(--focus);
        outline-offset: 2px;
      }}

      .segment.active {{
        background: var(--active-bg);
        border-color: var(--active-border);
        box-shadow: 0 18px 30px rgba(180, 83, 9, 0.25);
      }}

      .seg-index {{
        font-family: "Gill Sans", "Trebuchet MS", "Century Gothic", sans-serif;
        font-size: 0.75rem;
        text-transform: uppercase;
        letter-spacing: 0.1em;
        color: var(--accent);
        margin-bottom: 8px;
      }}

      .spanish {{
        font-size: 1.08rem;
        line-height: 1.45;
        color: var(--ink);
      }}

      .english {{
        margin-top: 8px;
        font-size: 0.9rem;
        color: #2b2b2b;
      }}

      .english.is-empty {{
        display: none;
      }}

      body.hide-english .english {{
        display: none;
      }}

      .visually-hidden {{
        position: absolute;
        width: 1px;
        height: 1px;
        padding: 0;
        margin: -1px;
        overflow: hidden;
        clip: rect(0, 0, 0, 0);
        border: 0;
      }}

      @keyframes fadeIn {{
        from {{ opacity: 0; transform: translateY(8px); }}
        to {{ opacity: 1; transform: translateY(0); }}
      }}

      @keyframes rise {{
        from {{ opacity: 0; transform: translateY(10px); }}
        to {{ opacity: 1; transform: translateY(0); }}
      }}

      @media (prefers-reduced-motion: reduce) {{
        header,
        .segment {{
          animation: none;
        }}
        .controls button,
        .controls select,
        .segment {{
          transition: none;
        }}
      }}

      @media (prefers-reduced-motion: no-preference) {{
        .segment {{
          animation: rise 420ms ease both;
          animation-delay: calc(var(--i, 0) * 12ms);
        }}
      }}

      @media (max-width: 720px) {{
        .page {{
          padding: 24px 18px 56px;
        }}
        .controls {{
          width: 100%;
        }}
        .controls button,
        .controls select {{
          width: 100%;
          justify-content: center;
        }}
      }}
    </style>
  </head>
  <body class="show-english">
    <div class="page">
      <header>
        <div>
          <h1>{safe_title}</h1>
          <p class="subtitle">Click any segment to jump to the matching Spanish audio.</p>
        </div>
        <div class="controls">
          <button id="playPause" type="button">Play</button>
          <button id="playThrough" type="button" aria-pressed="false">Play Through</button>
          <select id="speedSelect" aria-label="Playback speed">
            <option value="0.75">0.75x</option>
            <option value="1" selected>1.0x</option>
            <option value="1.25">1.25x</option>
            <option value="1.5">1.5x</option>
          </select>
          <label class="toggle">
            <input id="englishToggle" type="checkbox" checked />
            Show English
          </label>
        </div>
      </header>
      <main>
        <div id="segments" class="segments" aria-live="polite"></div>
      </main>
    </div>
    <audio id="audio" class="visually-hidden" preload="metadata" src="{audio_rel_path}"></audio>
    <script>
      window.STORY_DATA = {data_json};
    </script>
    <script>
      (() => {{
        const data = window.STORY_DATA || {{}};
        const segments = Array.isArray(data.segments) ? data.segments : [];
        const audio = document.getElementById("audio");
        const list = document.getElementById("segments");
        const playPause = document.getElementById("playPause");
        const playThroughButton = document.getElementById("playThrough");
        const speedSelect = document.getElementById("speedSelect");
        const englishToggle = document.getElementById("englishToggle");
        const audioPath = data.meta && data.meta.audio_path ? data.meta.audio_path : audio.src;
        if (audioPath) {{
          audio.src = audioPath;
        }}

        const buttons = [];
        let activeIndex = null;
        let activeEndMs = null;
        let playThroughEnabled = false;

        segments.forEach((seg, index) => {{
          const button = document.createElement("button");
          button.type = "button";
          button.className = "segment";
          button.style.setProperty("--i", index);
          button.setAttribute("data-index", String(index));

          const indexTag = document.createElement("div");
          indexTag.className = "seg-index";
          indexTag.textContent = seg.id ? seg.id.replace("seg_", "#") : `#${{index + 1}}`;

          const spanish = document.createElement("div");
          spanish.className = "spanish";
          spanish.textContent = seg.spanish || "(missing Spanish text)";

          const english = document.createElement("div");
          english.className = "english";
          english.textContent = seg.english || "";
          if (!seg.english) {{
            english.classList.add("is-empty");
          }}

          button.append(indexTag, spanish, english);
          button.addEventListener("click", () => {{
            activateSegment(index, true);
          }});

          list.appendChild(button);
          buttons.push(button);
        }});

        const updatePlayLabel = () => {{
          playPause.textContent = audio.paused ? "Play" : "Pause";
        }};

        const setPlayThrough = (enabled) => {{
          playThroughEnabled = enabled;
          playThroughButton.classList.toggle("is-active", enabled);
          playThroughButton.setAttribute("aria-pressed", String(enabled));
          playThroughButton.textContent = enabled ? "Stop Play Through" : "Play Through";
        }};

        const startPlayThrough = () => {{
          if (!segments.length) {{
            return;
          }}
          setPlayThrough(true);
          const startIndex = activeIndex === null ? 0 : activeIndex;
          activateSegment(startIndex, true);
        }};

        const scrollToActive = () => {{
          if (activeIndex === null) {{
            return;
          }}
          const element = buttons[activeIndex];
          if (element) {{
            element.scrollIntoView({{ behavior: "smooth", block: "center" }});
          }}
        }};

        const setActive = (index) => {{
          activeIndex = index;
          buttons.forEach((button, idx) => {{
            const isActive = idx === index;
            button.classList.toggle("active", isActive);
            if (isActive) {{
              button.setAttribute("aria-current", "true");
            }} else {{
              button.removeAttribute("aria-current");
            }}
          }});
          scrollToActive();
        }};

        const activateSegment = (index, shouldPlay) => {{
          if (index < 0 || index >= segments.length) {{
            return;
          }}
          const seg = segments[index];
          setActive(index);
          activeEndMs = seg.end_ms;
          audio.currentTime = (seg.start_ms || 0) / 1000;
          if (shouldPlay) {{
            const playPromise = audio.play();
            if (playPromise && playPromise.catch) {{
              playPromise.catch(() => {{}});
            }}
          }}
        }};

        const togglePlay = () => {{
          if (audio.paused) {{
            if (!segments.length) {{
              return;
            }}
            if (activeIndex === null) {{
              activateSegment(0, true);
              return;
            }}
            if (activeIndex !== null) {{
              const seg = segments[activeIndex];
              const nowMs = audio.currentTime * 1000;
              if (nowMs >= seg.end_ms - 10) {{
                audio.currentTime = (seg.start_ms || 0) / 1000;
              }}
              activeEndMs = seg.end_ms;
            }}
            const playPromise = audio.play();
            if (playPromise && playPromise.catch) {{
              playPromise.catch(() => {{}});
            }}
          }} else {{
            audio.pause();
          }}
        }};

        const stepSegment = (delta) => {{
          if (!segments.length) {{
            return;
          }}
          if (activeIndex === null) {{
            activateSegment(0, true);
            return;
          }}
          const next = Math.min(Math.max(activeIndex + delta, 0), segments.length - 1);
          activateSegment(next, true);
        }};

        playPause.addEventListener("click", togglePlay);
        playThroughButton.addEventListener("click", () => {{
          if (playThroughEnabled) {{
            setPlayThrough(false);
            return;
          }}
          startPlayThrough();
        }});
        speedSelect.addEventListener("change", () => {{
          audio.playbackRate = parseFloat(speedSelect.value);
        }});
        englishToggle.addEventListener("change", () => {{
          document.body.classList.toggle("hide-english", !englishToggle.checked);
        }});

        audio.addEventListener("timeupdate", () => {{
          if (activeEndMs == null) {{
            return;
          }}
          if (audio.currentTime * 1000 >= activeEndMs) {{
            if (playThroughEnabled && activeIndex !== null && activeIndex < segments.length - 1) {{
              activateSegment(activeIndex + 1, true);
              return;
            }}
            audio.pause();
            if (playThroughEnabled) {{
              setPlayThrough(false);
            }}
          }}
        }});

        audio.addEventListener("play", updatePlayLabel);
        audio.addEventListener("pause", updatePlayLabel);
        audio.addEventListener("ended", () => {{
          updatePlayLabel();
          if (playThroughEnabled) {{
            setPlayThrough(false);
          }}
        }});

        document.addEventListener("keydown", (event) => {{
          const tag = event.target && event.target.tagName ? event.target.tagName.toLowerCase() : "";
          const isFormField = ["input", "textarea", "select"].includes(tag);
          if (event.code === "Space" && !isFormField && tag !== "button") {{
            event.preventDefault();
            togglePlay();
          }}
          if (event.code === "ArrowDown" && !isFormField) {{
            event.preventDefault();
            stepSegment(1);
          }}
          if (event.code === "ArrowUp" && !isFormField) {{
            event.preventDefault();
            stepSegment(-1);
          }}
        }});

        updatePlayLabel();
      }})();
    </script>
  </body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a clickable story player for the combined markdown + MP3.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Combined markdown file.")
    parser.add_argument("--audio", type=Path, default=DEFAULT_AUDIO, help="Spanish MP3 file.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Output directory root.")
    parser.add_argument("--pad-ms", type=int, default=DEFAULT_PAD_MS, help="Pad between segments in milliseconds.")
    parser.add_argument("--alignment", type=Path, default=None, help="Optional alignment JSON with real timestamps.")
    parser.add_argument("--title", type=str, default=None, help="Override title in the HTML viewer.")
    args = parser.parse_args()

    if not args.input.exists():
        raise FileNotFoundError(f"Markdown input not found: {args.input}")
    if not args.audio.exists():
        raise FileNotFoundError(f"Audio file not found: {args.audio}")

    output_dir = args.output_dir
    source_dir = output_dir / "source"
    build_dir = output_dir / "build"
    build_audio_dir = build_dir / "audio"
    source_dir.mkdir(parents=True, exist_ok=True)
    build_dir.mkdir(parents=True, exist_ok=True)
    build_audio_dir.mkdir(parents=True, exist_ok=True)

    source_md = source_dir / args.input.name
    source_audio = source_dir / args.audio.name
    shutil.copy2(args.input, source_md)
    shutil.copy2(args.audio, source_audio)

    md_text = args.input.read_text(encoding="utf-8")
    title = args.title or extract_title(md_text)

    segments, used_combined, _ = build_segments(md_text)
    if not segments:
        raise RuntimeError("No segments parsed from the markdown. Check formatting rules.")

    duration_ms = get_audio_duration_ms(args.audio)
    allocate_timings(segments, duration_ms, args.pad_ms)

    alignment_used = False
    if args.alignment:
        alignment_used = apply_alignment(segments, args.alignment)

    audio_rel_path = Path(os.path.relpath(source_audio, build_dir)).as_posix()

    metadata = {
        "title": title,
        "audio_path": audio_rel_path,
        "duration_ms": duration_ms,
        "pad_ms": args.pad_ms,
        "segment_count": len(segments),
        "used_combined_section": used_combined,
        "alignment_used": alignment_used,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    data = {"meta": metadata, "segments": segments}

    segments_json = json.dumps(data, ensure_ascii=False, indent=2)
    segments_path = build_dir / "segments.json"
    segments_path.write_text(segments_json, encoding="utf-8")

    embedded_json = json.dumps(data, ensure_ascii=False)
    embedded_json = embedded_json.replace("</", "<\\/")
    html = build_html(title=title, audio_rel_path=audio_rel_path, data_json=embedded_json)
    (build_dir / "index.html").write_text(html, encoding="utf-8")

    print(f"Wrote segments to: {segments_path}")
    print(f"Wrote player to:  {build_dir / 'index.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
