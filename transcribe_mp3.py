import os
import re
import math
import tempfile
from pathlib import Path

import speech_recognition as sr
from moviepy.editor import AudioFileClip


def chunk_and_export_wavs(mp3_path: Path, chunk_seconds: int = 30) -> list[Path]:
    """
    Split MP3 into ~chunk_seconds WAV files (16kHz mono PCM) using moviepy.
    Returns a list of temp WAV paths in order.
    """
    clip = AudioFileClip(str(mp3_path))
    duration = clip.duration  # seconds (float)

    tmpdir = Path(tempfile.mkdtemp(prefix="mp3_chunks_"))
    wav_paths: list[Path] = []

    n_chunks = math.ceil(duration / chunk_seconds)
    for i in range(n_chunks):
        start = i * chunk_seconds
        end = min((i + 1) * chunk_seconds, duration)

        sub = clip.subclip(start, end)
        wav_path = tmpdir / f"chunk_{i:03d}.wav"

        # Write mono, 16kHz, 16-bit PCM WAV (ideal for speech rec)
        sub.write_audiofile(
            str(wav_path),
            fps=16000,
            nbytes=2,
            codec="pcm_s16le",
            ffmpeg_params=["-ac", "1"],  # force mono
            verbose=False,
            logger=None,
        )
        wav_paths.append(wav_path)

    clip.close()
    return wav_paths


def recognize_chunks(wav_paths: list[Path], language="en-US") -> list[str]:
    """
    Transcribe each WAV chunk with Google Web Speech via SpeechRecognition.
    Returns raw text pieces (one per chunk).
    """
    r = sr.Recognizer()
    texts: list[str] = []

    for p in wav_paths:
        with sr.AudioFile(str(p)) as source:
            audio = r.record(source)

        # Try Google first; if it fails, keep empty string for that chunk
        try:
            txt = r.recognize_google(audio, language=language)
        except sr.UnknownValueError:
            txt = ""  # couldn’t understand this chunk
        except sr.RequestError as e:
            # Network / quota / service down — surface a hint and stop early
            raise SystemExit(f"Speech API request error: {e}")

        texts.append(txt.strip())
    return texts


# --- Simple formatting helpers (light auto punctuation & paragraphing) ---

_ABBREV = {"mr", "mrs", "ms", "dr", "jr", "sr", "st", "vs", "u.s", "u.s.a", "gen", "col", "pres", "gov"}

def _ensure_terminal_punct(s: str) -> str:
    s = s.rstrip()
    if not s:
        return s
    if s[-1] in ".?!":
        return s
    return s + "."

def _smart_capitalize(s: str) -> str:
    s = s.strip()
    if not s:
        return s
    return s[0].upper() + s[1:]

def light_sentence_split(text: str) -> list[str]:
    """
    Rule-of-thumb splitter:
    - split on [.?!]
    - keep abbreviations together
    - fix edge cases where there’s no punctuation between chunks
    """
    raw = re.split(r"([.?!])", text)
    # raw looks like: ['Hello world', '.', ' this is next', '.', ' last one', '!', '']
    sentences = []
    buf = ""
    for piece in raw:
        if piece in [".", "?", "!"]:
            buf += piece
            sentences.append(buf.strip())
            buf = ""
        else:
            if buf:
                buf += piece
            else:
                buf = piece

    if buf.strip():
        sentences.append(buf.strip())

    # Merge false splits from abbreviations like "Pres. Jackson"
    merged = []
    i = 0
    while i < len(sentences):
        s = sentences[i]
        # If previous sentence ends with a known abbrev + '.', merge with next
        if re.search(r"\b([A-Za-z]\.|" + "|".join(re.escape(a) + r"\." for a in _ABBREV) + r")$", s.lower()):
            if i + 1 < len(sentences):
                s = (s + " " + sentences[i + 1]).strip()
                i += 1
        merged.append(s)
        i += 1
    return merged


def lightly_format(texts: list[str], sentences_per_paragraph: int = 4) -> str:
    """
    Combine chunk texts, add terminal punctuation where missing,
    capitalize sentence starts, and group into short paragraphs.
    """
    combined = " ".join(t for t in texts if t).strip()

    # First pass: split into sentences (rough)
    sentences = light_sentence_split(combined)
    clean_sents = []
    for s in sentences:
        s = s.strip()
        if not s:
            continue
        s = _ensure_terminal_punct(s)
        s = _smart_capitalize(s)
        clean_sents.append(s)

    # Group into short paragraphs
    paras = []
    for i in range(0, len(clean_sents), sentences_per_paragraph):
        block = " ".join(clean_sents[i:i + sentences_per_paragraph]).strip()
        paras.append(block)

    return "\n\n".join(paras).strip()


def transcribe_mp3_to_txt(
    mp3_path: str,
    out_txt: str | None = None,
    chunk_seconds: int = 30,
    language: str = "en-US",
) -> str:
    """
    Main helper you can call from code or CLI.
    Returns the final formatted transcript (and writes a file if out_txt given).
    """
    mp3 = Path(mp3_path)
    if not mp3.exists():
        raise FileNotFoundError(f"MP3 not found: {mp3}")

    wav_chunks = chunk_and_export_wavs(mp3, chunk_seconds=chunk_seconds)
    raw_texts = recognize_chunks(wav_chunks, language=language)
    final_text = lightly_format(raw_texts, sentences_per_paragraph=4)

    if out_txt:
        Path(out_txt).write_text(final_text, encoding="utf-8")

    # Cleanup temp chunks directory
    if wav_chunks:
        try:
            for p in wav_chunks:
                p.unlink(missing_ok=True)
            wav_chunks[0].parent.rmdir()
        except Exception:
            pass

    return final_text


if __name__ == "__main__":
    # Change these if you want different file names
    INPUT_MP3 = "andrew_jackson_snippet.mp3"
    OUTPUT_TXT = "andrew_jackson_snippet.txt"

    print("Transcribing... (this uses Google Web Speech; internet required)")
    text = transcribe_mp3_to_txt(INPUT_MP3, OUTPUT_TXT, chunk_seconds=30, language="en-US")
    print(f"Done. Wrote: {OUTPUT_TXT}\n")
    # Also echo first few lines to console
    print(text[:800] + ("\n..." if len(text) > 800 else ""))
