"""
Generate Spanish audio (MP3) from your combined markdown using edge-tts.

- Reads:  story_english_spanish_combined.md
- Extracts: the "## 2. Spanish:" section ONLY
- Outputs:  story_spanish.mp3  (plus optional .vtt captions)

Usage (from your venv):
  (ll_env) PS> python test.py

Optional flags:
  (ll_env) PS> python test.py --voice es-MX-DaliaNeural
  (ll_env) PS> python test.py --rate "-5%" --pitch "+0Hz"
  (ll_env) PS> python test.py --write-vtt
  (ll_env) PS> python test.py --build-player
"""

from __future__ import annotations

import argparse
import asyncio
import re
import subprocess
import sys
from pathlib import Path

import edge_tts


DEFAULT_INPUT = Path(r"C:\Users\Brlan\Documents\Coding\concept\words\words-python\story_english_spanish_combined.md")
DEFAULT_OUT_MP3 = Path(r"C:\Users\Brlan\Documents\Coding\concept\words\words-python\story_spanish.mp3")
DEFAULT_OUT_VTT = Path(r"C:\Users\Brlan\Documents\Coding\concept\words\words-python\story_spanish.vtt")

# Good LATAM-ish defaults (try these first)
DEFAULT_VOICE = "es-MX-DaliaNeural"  # alt: es-MX-JorgeNeural, es-US-AlonsoNeural, es-ES-ElviraNeural
DEFAULT_RATE = "-5%"                # slightly slower for storytelling
DEFAULT_PITCH = "+0Hz"              # leave neutral; you can try "-2Hz" for slightly deeper


SPANISH_HEADER = r"^##\s*2\.\s*Spanish\s*:\s*$"
NEXT_HEADER = r"^##\s*\d+\.\s*"


def extract_spanish_section(md_text: str) -> str:
    """
    Extracts the markdown content under '## 2. Spanish:' until the next '## X.' header.
    Returns plain-ish text optimized for narration.
    """
    lines = md_text.splitlines()
    start_idx = None

    for i, line in enumerate(lines):
        if re.match(SPANISH_HEADER, line.strip(), flags=re.IGNORECASE):
            start_idx = i + 1
            break

    if start_idx is None:
        raise ValueError("Could not find the header '## 2. Spanish:' in the markdown file.")

    end_idx = len(lines)
    for j in range(start_idx, len(lines)):
        if re.match(NEXT_HEADER, lines[j].strip()):
            end_idx = j
            break

    section = "\n".join(lines[start_idx:end_idx]).strip()

    # Clean up markdown-ish artifacts for smoother speech
    section = section.replace("**", "")  # remove bold markers
    section = section.replace("*", "")   # remove italics markers (simple)
    section = re.sub(r"`([^`]*)`", r"\1", section)  # inline code -> plain text

    # Remove accidental separators like "---" if present
    section = re.sub(r"^\s*---\s*$", "", section, flags=re.MULTILINE).strip()

    # Normalize spacing: keep paragraph breaks, but avoid huge gaps
    section = re.sub(r"\n{3,}", "\n\n", section).strip()

    return section


async def synthesize_to_files(
    text: str,
    out_mp3: Path,
    out_vtt: Path | None,
    voice: str,
    rate: str,
    pitch: str,
) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)

    # Ensure output directory exists
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    if out_vtt is not None:
        out_vtt.parent.mkdir(parents=True, exist_ok=True)

    if out_vtt is not None:
        await communicate.save(str(out_mp3), str(out_vtt))
    else:
        await communicate.save(str(out_mp3))


def main() -> int:
    parser = argparse.ArgumentParser(description="Create Spanish MP3 narration from a markdown file using edge-tts.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Path to the combined markdown file.")
    parser.add_argument("--out-mp3", type=Path, default=DEFAULT_OUT_MP3, help="Output MP3 file path.")
    parser.add_argument("--out-vtt", type=Path, default=DEFAULT_OUT_VTT, help="Output VTT captions file path.")
    parser.add_argument("--voice", type=str, default=DEFAULT_VOICE, help="Edge TTS voice name.")
    parser.add_argument("--rate", type=str, default=DEFAULT_RATE, help="Speaking rate, e.g. '-5%' or '+10%'.")
    parser.add_argument("--pitch", type=str, default=DEFAULT_PITCH, help="Pitch adjustment, e.g. '+0Hz', '-2Hz'.")
    parser.add_argument("--write-vtt", action="store_true", help="Also write .vtt captions alongside the MP3.")
    parser.add_argument(
        "--build-player",
        action="store_true",
        help="After generating the MP3, build the clickable story player.",
    )
    parser.add_argument(
        "--player-output",
        type=Path,
        default=None,
        help="Optional output directory for the story player build.",
    )
    args = parser.parse_args()

    if not args.input.exists():
        raise FileNotFoundError(f"Input markdown not found: {args.input}")

    md_text = args.input.read_text(encoding="utf-8")
    spanish_text = extract_spanish_section(md_text)

    if len(spanish_text.strip()) < 50:
        raise ValueError("Extracted Spanish text looks too short—check the markdown content/headers.")

    out_vtt = args.out_vtt if args.write_vtt else None

    asyncio.run(
        synthesize_to_files(
            text=spanish_text,
            out_mp3=args.out_mp3,
            out_vtt=out_vtt,
            voice=args.voice,
            rate=args.rate,
            pitch=args.pitch,
        )
    )

    print(f"✅ Wrote Spanish narration to: {args.out_mp3}")
    if out_vtt is not None:
        print(f"✅ Wrote captions to:       {out_vtt}")
    print(f"Voice: {args.voice} | Rate: {args.rate} | Pitch: {args.pitch}")

    if args.build_player:
        builder = Path(__file__).resolve().parent / "tools" / "build_clickable_story.py"
        if not builder.exists():
            raise FileNotFoundError(f"Story player builder not found: {builder}")
        cmd = [
            sys.executable,
            str(builder),
            "--input",
            str(args.input),
            "--audio",
            str(args.out_mp3),
        ]
        if args.player_output is not None:
            cmd += ["--output-dir", str(args.player_output)]
        subprocess.run(cmd, check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
