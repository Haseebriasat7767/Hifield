"""Phoneme-aware speech articulation planner.

Uses eSpeak NG/ eSpeak IPA when installed. Phone boundaries are estimated inside
provider-aligned word spans; this is not a neural forced aligner.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from typing import Any

# IPA phone classes mapped to the Hifield facial control vocabulary.
_ROUND = set("uʊoɔɒw")
_WIDE = set("iɪeɛj")
_TEETH = set("fvθð")
_CLOSED = set("bmp")
_TONGUE = set("tdnszlɹr")
_VOWELS = set("aeiouyɑɐɜɞəɪʊʌɔæɒɛɚɝ")

def _ipa_phones(text: str) -> list[str]:
    value = re.sub(r"[ˈˌːˑ.\s]", "", text.lower())
    digraphs = ("tʃ", "dʒ", "aɪ", "eɪ", "ɔɪ", "aʊ", "oʊ", "əʊ", "ɪə", "eə", "ʊə")
    phones: list[str] = []
    i = 0
    while i < len(value):
        pair = value[i:i+2]
        if pair in digraphs:
            phones.append(pair); i += 2
        else:
            ch = value[i]
            if ch not in "ˌˈː":
                phones.append(ch)
            i += 1
    return phones

def _fallback_phones(word: str) -> list[str]:
    value = re.sub(r"[^a-z]", "", word.lower())
    if not value:
        return []
    phones, i = [], 0
    digraphs = ("tion", "tch", "sh", "ch", "th", "ph", "wh", "ng", "qu", "ee", "oo", "ou", "ow", "ai", "ay", "ea", "oi", "oy", "igh")
    while i < len(value):
        match = next((p for p in digraphs if value.startswith(p, i)), None)
        if match:
            phones.append({"sh":"ʃ","ch":"tʃ","th":"θ","ph":"f","ng":"ŋ","qu":"k","ee":"i","oo":"u","ou":"aʊ","ow":"aʊ","ai":"eɪ","ay":"eɪ","ea":"i","oi":"ɔɪ","oy":"ɔɪ","igh":"aɪ","tch":"tʃ","tion":"ʃən","wh":"w"}.get(match, match))
            i += len(match)
        else:
            ch=value[i]
            phones.append({"a":"æ","e":"ɛ","i":"ɪ","o":"ɒ","u":"ʌ","c":"k","g":"ɡ","y":"j"}.get(ch,ch))
            i += 1
    return phones

def phone_viseme(phone: str) -> str:
    p = phone.lower()
    if p in _CLOSED: return "closed"
    if p in _TEETH: return "teeth"
    if p in _ROUND or p in {"tʃ","dʒ"}: return "round"
    if p in _WIDE: return "wide"
    if p in _TONGUE or p in {"ŋ","ʃ","ʒ","h"}: return "tongue"
    if any(ch in _VOWELS for ch in p): return "open"
    return "neutral"

def build_phoneme_timeline(words: list[dict[str, Any]], fps: int = 24) -> dict[str, Any]:
    if fps not in (12,24,30):
        raise ValueError("FPS must be 12, 24 or 30.")
    executable = shutil.which("espeak-ng") or shutil.which("espeak")
    timeline: list[dict[str, Any]] = []
    method = "grapheme_fallback_estimated"
    for word in words[:2000]:
        text = str(word.get("word", "")).strip()
        start, end = float(word.get("start", 0)), float(word.get("end", 0))
        if not text or end <= start:
            continue
        phones: list[str] = []
        if executable:
            try:
                result = subprocess.run(
                    [executable, "-q", "--ipa=3", text],
                    capture_output=True, text=True, timeout=2, check=False,
                )
                if result.returncode == 0:
                    phones = _ipa_phones(result.stdout.strip())
                    if phones: method = "espeak_ipa_phone_sequence_with_estimated_word_internal_timing"
            except (OSError, subprocess.TimeoutExpired):
                phones = []
        if not phones:
            phones = _fallback_phones(text)
        if not phones:
            continue
        weights = [1.65 if any(ch in _VOWELS for ch in p) else 1.0 for p in phones]
        total = sum(weights)
        cursor = start
        for index, (phone, weight) in enumerate(zip(phones, weights)):
            phone_start = cursor
            phone_end = end if index == len(phones)-1 else cursor + (end-start)*weight/total
            timeline.append({
                "word": text, "phone": phone, "viseme": phone_viseme(phone),
                "start": round(phone_start, 5), "end": round(phone_end, 5),
                "confidence": "estimated_within_word_span",
            })
            cursor = phone_end
    return {
        "format": "hifield_phoneme_timeline_v1",
        "method": method,
        "fps": fps,
        "phonemes": timeline,
        "phoneme_count": len(timeline),
        "limitations": [
            "Phone sequence uses eSpeak IPA when installed, otherwise a lightweight grapheme fallback.",
            "Phone start/end times are proportionally estimated inside ASR word timestamps; no acoustic forced alignment is performed.",
            "Coarticulation, dialect, singing and overlapping speakers require specialist alignment and animator review.",
        ],
    }
