# James Talarico Story Player

This branch is a minimal, self contained build of the clickable bilingual
story player. It parses the combined English and Spanish markdown, estimates
timestamps across the Spanish MP3, and generates a local HTML viewer that plays
the correct segment when you click a line.

## Quick Start
1) Build the viewer:
   - `python tools/build_clickable_story.py`
2) Open the player:
   - `story_player/story_001/build/index.html` (double click in Chrome)

## Inputs
- `story_english_spanish_combined.md`
- `story_spanish.mp3`

## Outputs
```
story_player/
  story_001/
    source/
      story_english_spanish_combined.md
      story_spanish.mp3
    build/
      segments.json
      index.html
```

## How the Build Works
`tools/build_clickable_story.py` performs these steps:
1) Reads the combined markdown.
2) Extracts the bilingual segment pairs:
   - If a `## 3. En-Es:` section exists, it is used.
   - Otherwise the full file is parsed.
3) Creates segment objects with both English and Spanish text.
4) Probes MP3 duration and allocates timestamps by text length.
5) Writes `segments.json` and a standalone `index.html`.

### Parsing Rules
The parser supports these patterns inside the combined section:
- Pattern 1:
  - English line(s) first
  - Spanish line(s) next
  - Blank line separates segments
- Pattern 2:
  - `EN:` and `ES:` prefixes (blank line separates segments)

If neither is fully obvious, it uses a small language heuristic to split the
paragraph in a reasonable way.

### Timestamp Allocation
Phase 1 uses proportional allocation:
- Weight each segment by Spanish length (fallback to English).
- Distribute full MP3 duration across segments by weight.
- Add a small pad between segments (`--pad-ms`, default 75 ms).

Duration probing order:
1) `ffprobe` (if installed)
2) `pydub` (if installed)
3) `mutagen` (included in `requirements.txt`)

### Optional Alignment
You can supply a JSON with real timings:
- `python tools/build_clickable_story.py --alignment alignment.json`

The alignment file can be:
- A list of `{id, start_ms, end_ms}` or `{start, end}` objects
- Or `{ "segments": [ ... ] }`

If `start` or `end` are less than 1000, they are treated as seconds.

## Viewer Behavior (index.html)
- Click a segment to seek and play its portion of the MP3
- Active segment is highlighted and auto scrolled into view
- Audio auto pauses at the segment end
- Play Through button plays all segments sequentially
- Keyboard:
  - Space: play or pause
  - ArrowDown: next segment
  - ArrowUp: previous segment
- English text can be hidden with the toggle

The JSON is embedded directly into the HTML so it works over `file://`.

## CLI Options
```
python tools/build_clickable_story.py --help
```
Common flags:
- `--input` path to markdown
- `--audio` path to mp3
- `--output-dir` output root (default story_player/story_001)
- `--pad-ms` padding between segments
- `--alignment` alignment JSON
- `--title` override title text

## Optional Audio Regeneration
`test.py` can regenerate the Spanish MP3 using edge-tts and rebuild the player:
- `python test.py --build-player`

`edge-tts` is not included in requirements. Install separately if needed.

## Integrating Into Another Project
Copy these files into the new repo:
- `tools/build_clickable_story.py`
- `story_english_spanish_combined.md`
- `story_spanish.mp3`
- (Optional) `test.py` if you want edge-tts generation

Then run:
- `python tools/build_clickable_story.py`

The outputs will appear under `story_player/story_001/build/`.
