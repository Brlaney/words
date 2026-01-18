# James Talarico Story Player

This branch contains only the files needed to build and view the clickable
story player for the bilingual James Talarico story.

## Build
- `python tools/build_clickable_story.py`
- Output: `story_player/story_001/build/index.html`

## Open
- Double-click `story_player/story_001/build/index.html` in Chrome.

## Optional Audio Regeneration
`test.py` can regenerate the Spanish MP3 via edge-tts and then rebuild the player:
- `python test.py --build-player`

If you plan to use `test.py`, install edge-tts separately.
