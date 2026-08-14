
#!/usr/bin/env python3
"""
translation_agent.py — Translation agent that routes text through translate_text.py
based on source language detection.
"""

import subprocess
import sys
import os
import tempfile
import re
import time
from datetime import datetime

REJECTION_MSG = "Please try again. 請再嘗試. Harap coba lagi."


def get_target(source_class):
    """Determine target language code.
    en/zh → Indonesian
    id/fil/ja/ko/anything else → Simplified Chinese
    unsupported → None (reject)
    """
    if source_class == "unsupported":
        return None
    elif source_class in ("en", "zh"):
        return "id"
    else:
        return "zh"

def get_script_path():
    """Resolve translate_text.py relative to this script's location."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(script_dir, "translate_text.py")

def get_temp_dir():
    """Get a writable temp directory (works on Termux too)."""
    # tempfile.gettempdir() handles this correctly
    return tempfile.gettempdir()

def cjk_ratio(text):
    """Return the ratio of CJK characters in text (0.0 to 1.0)."""
    if not text:
        return 0.0
    cjk_count = sum(1 for c in text
                    if '\u4e00' <= c <= '\u9fff'      # CJK ideographs
                    or '\u3000' <= c <= '\u303f'      # CJK punctuation
                    or '\u3400' <= c <= '\u4dbf')     # CJK Ext A
    return cjk_count / len(text)

def has_hangul(text):
    return any('\uac00' <= c <= '\ud7af' for c in text)

def has_kana(text):
    return any('\u3040' <= c <= '\u30ff' for c in text)

def is_indonesian(text):
    """Return probability (0.0 to 1.0) that text is Indonesian.
    1.0 = strong word markers (very reliable)
    0.7 = soft word markers (could be Malay or ambiguous)
    0.5 = regex patterns (strict — requires 2+ matches)
    0.3 = regex patterns (loose — only 1 match)
    0.0 = not detected
    """

    # ── Tokenize: split on whitespace AND CJK character boundaries ──
    # This handles mixed language like "我去makan" → ["我", "去", "makan"]
    import re as _re
    tokens = _re.split(r'([\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff])', text.lower())
    # CJK chars become their own tokens; keep the non-CJK parts
    words = set()
    for token in tokens:
        token = token.strip()
        if not token:
            continue
        # If it's a CJK char, add it as-is (won't match any marker)
        if _re.match(r'[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]$', token):
            words.add(token)
        else:
            # Split non-CJK parts on whitespace/punctuation
            for word in _re.findall(r'[a-z]+', token):
                words.add(word)

    word_count = len([w for w in words if not _re.match(r'[\u4e00-\u9fff]', w)])
    # ── Strong markers — uniquely or predominantly Indonesian ──
    strong_markers = {
        "yang", "di", "ke", "dari", "dengan", "untuk", "adalah",
        "ini", "itu", "dan", "atau", "tidak", "apa", "kabar",
        "halo", "hai", "terima", "kasih", "saya", "kamu", "dia", "kita",
        "mereka", "bisa", "sudah", "belum", "akan", "bagaimana",
        "kenapa", "karena", "jika", "tapi", "lagi",
        "iya", "ngomong", "tuh", "kurang", "jelas", "bahasa",
        "sih", "dong", "nih", "kok", "lho", "kan", "pun",
        "masih", "hanya", "seperti", "oleh", "tentang",
        "nenek", "kakek", "ayah", "ibu", "mama", "papa",
        "kakak", "adik", "sepupu", "bibi", "paman", "tante", "om",
        "buah", "rumah", "makan", "minum", "tidur", "pergi",
        "datang", "bagus", "jelek", "besar", "kecil", "cepat",
        "lambat", "baru", "tua", "anak", "orang", "teman",
        "keluarga", "siang", "malam", "pagi", "sore",
        "lihat", "baca", "tulis", "bilang", "tanya", "jawab",
        "tahu", "ingat", "lupa", "mau", "ingin", "harus", "boleh",
        "jago", "nomor", "uang", "harga", "barang", "surat",
        "sekolah", "kerja", "bisnis", "jalan", "kota", "desa",
        "gue", "lu", "gw", "el", "aq", "qk", "gpp",
        "gimana", "dgn", "utk", "sdh", "blm", "jg", "btw",
    }

    if words & strong_markers:
        return 1.0

    # ── Soft markers — Indonesian but also common in Malay or ambiguous ──
    soft_markers = {
        "tuan", "menit", "jam", "hari", "bulan", "tahun",
        "berapa", "berapa", "mana", "kapan", "dimana",
        "atas", "bawah", "depan", "belakang", "dalam", "luar",
        "putih", "hitam", "merah", "kuning", "hijau", "biru",
        "satu", "dua", "tiga", "empat", "lima", "enam",
        "tujuh", "delapan", "sembilan", "sepuluh",
        "nasi", "goreng", "air", "teh", "kopi",
    }

    if words & soft_markers:
        return 0.7

    # ── Regex patterns — stricter, requires multiple matches ──
    if word_count >= 4:
        indo_patterns = [
            # Indonesian affix patterns — more specific than before
            r'\bber\w{3,}an\b',       # ber-...-an (berjalan, bermain)
            r'\bber\w{3,}i\b',        # ber-...-i  (beri, berdiri)
            r'\bter\w{3,}an\b',       # ter-...-an (terbakaran)
            r'\bter\w{3,}i\b',        # ter-...-i  (terlihat)
            r'\bke\w{3,}an\b',        # ke-...-an  (kehilangan)
            r'\bme\w{3,}i\b',         # me-...-i   (menulis → but need root form)
            r'\bdi\w{3,}i\b',         # di-...-i   (ditulis)
            r'\b\w{4,}kan\b',         # -kan suffix (makan, buatkan) — raised from 1,10 to 4 min
            r'\b\w{4,}nya\b',         # -nya suffix — raised from 5 to match Indonesian words
            r'\b\w{4,}lah\b',         # -lah emphatic
            r'\b\w{4,}kah\b',         # -kah question
            r'\b\w{4,}pun\b',         # -pun emphatic
        ]
        indo_regex = re.compile('|'.join(indo_patterns), re.IGNORECASE)
        matches = indo_regex.findall(text)
        # Strict: require 2+ different regex matches for higher confidence
        if len(matches) >= 2:
            return 0.5

        # Single match — low confidence
        if len(matches) == 1:
            return 0.3

    return 0.0



# Try to import langdetect; set flag if unavailable
try:
    from langdetect import detect, detect_langs, DetectorFactory
    DetectorFactory.seed = 0
    HAS_LANGDETECT = True
except ModuleNotFoundError:
    HAS_LANGDETECT = False

def detect_language(text):
      """Detect language using langdetect. Returns (lang_code, probability) or (None, None)."""
      if not HAS_LANGDETECT:
          return None, None
      try:
          # Returns list like [en:0.57, id:0.28, ...]
          probs = detect_langs(text)

          if not probs:
               return None, None

          # Confidence check: if "en" is top but weak, look for "id"
          top = probs[0]

          if top.lang == "en" and top.prob < 0.9:
              for p in probs:
                   if p.lang == "id" and p.prob > 0.1:
                      return "id", round(p.prob, 4)

          return top.lang, round(top.prob, 4)

      except Exception:
         return None, None

def classify_source(text):
    """Returns (actual language_code, probability) or ('zh', 1.0) or ('unsupported', 0.0)."""

    # ── Chinese check: only if CJK characters dominate ──
    ratio = cjk_ratio(text)

    if ratio >= 0.5:
        # Majority CJK → classify as Chinese
        return "zh", 1.0, "cjk_ratio"

    if ratio > 0.0:
        # Some CJK but not majority → mixed language
        # Check Indonesian markers first (handles 嫲嫲 + Indonesian)
        prob = is_indonesian(text)
        if prob > 0:
            return "id", prob, "cjk_ratio_is_indonesian"

        if HAS_LANGDETECT:
            lang, prob = detect_language(text)
            if lang is not None:
                # Only accept known languages, reject the rest
                if lang in ("en", "zh", "id", "fil", "ja", "ko", "fr", "de", "es", "pt"):
                    # If langdetect says Korean but there's no Hangul, it's wrong.
                    # CJK ideographs without Hangul/Kana = Chinese. 
                    if lang == "ko" and not has_hangul(text):
                        return "zh", 0.9, "cjk_ratio_no_hangul"
                    if lang == "ja" and not has_kana(text):
                        return "zh", 0.9, "cjk_ratio_no_kana"
                    return lang, prob, "cjk_ratio_langdetect" # e.g. "en 1.0", "id 0.1", "fil 0.2", "ja 0.3", "ko 0.4", "fr 0.4", etc.

                # Unknown/rare language → reject
                return "zh", 0.3, "cjk_ratio_langdetect_unknown"

    prob = is_indonesian(text)
    if prob > 0:
        return "id", prob, "is_indonesian"

    if len(text.strip()) < 20 and text.isascii():
        return "en", 0.0, "short_ascii"

    if HAS_LANGDETECT:
        lang, prob = detect_language(text)
        if lang is not None:
            # Only accept known languages, reject the rest
            if lang in ("en", "zh", "id", "fil", "ja", "ko", "fr", "de", "es", "pt"):
                return lang, prob, "langdetect" # e.g. "en 1.0", "id 0.1", "fil 0.2", "ja 0.3", "ko 0.4", "fr 0.4", etc.
            # Unknown/rare language → reject
            return "unsupported", 0.0, "langdetect_unknown"

    return "en", 0.0, "classify_source_default_return"


def needs_file_method(text):
    """
    Return True if we should use Option 2 (--file) instead of
    Option 1 (direct argument).
    """
    if len(text) > 200:
        return True
    if "\n" in text:
        return True
    special_chars = set('"\'$\\`!&|;<>')
    if any(c in special_chars for c in text):
        return True
    return False

def run_translate(text, target_lang, source_lang):
    """Run translate_text.py and return translated text, or None."""
    script = get_script_path()

    if needs_file_method(text):
        tmp_path = os.path.join(get_temp_dir(), "translate_input.txt")
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(text)
            cmd = ["python3", script, "--file", tmp_path,
                   "--target", target_lang, "--source", source_lang]
        except Exception as e:
            print(f"Error writing temp file: {e}", file=sys.stderr)
            return None
    else:
        cmd = ["python3", script, text, "--target", target_lang, "--source", source_lang]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True,
                                timeout=60)
        if result.returncode != 0:
            print(f"translate_text.py failed (exit {result.returncode})",
                  file=sys.stderr)
            print(f"stderr: {result.stderr}", file=sys.stderr)
            return None
        return parse_output(result.stdout)
    except FileNotFoundError:
        print(f"Script not found: {script}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"Error running translate_text.py: {e}", file=sys.stderr)
        return None

def parse_output(stdout):
    """Extract translated text from translate_text.py output."""
    lines = stdout.splitlines()
    # Try format: 🌐 Translated (<code>): <text>
    capturing = False
    parts = []
    for line in lines:
        if re.match(r'^🌐 Translated \(.+\):', line):
            after = re.sub(r'^🌐 Translated \(.+\):\s*', '', line)
            if after.strip():
                parts.append(after.strip())
            capturing = True
            continue
        if capturing:
            if re.match(r'^=]{3,}$', line.strip()):   # ← stop at === separator
                break
            if re.match(r'^[-]{3,}$', line.strip()):   # ← skip --- separator
                continue
            if re.match(r'^(💾|✅|❌)', line.strip()):        # ← stop at save/done/error lines
                break
            parts.append(line)
    if parts:
        return "\n".join(parts).strip()

    # Fallback: skip separator lines (---, ===, etc.)
    # and return remaining non-empty lines
    result = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if re.match(r'^[-=]{3,}$', stripped):
            continue
        result.append(stripped)

    return "\n".join(result).strip() if result else None

def translate(text, timing_info=None):
    """
    Main translation function. Returns the translated string,
    or the rejection message if unsupported/error.
    """
    source_class, source_prob, source_method = classify_source(text)
    target = get_target(source_class)

    if target is None:
        return REJECTION_MSG

    translate_start = time.time()
    stdout = run_translate(text, target, source_class)
    translate_end = time.time()

    if timing_info is not None:
        timing_info['run_translate_duration'] = translate_end - translate_start
        timing_info['source_lang'] = source_class
        timing_info['target_lang'] = target
        timing_info['source_prob'] = source_prob
        timing_info['source_method'] = source_method

    if stdout is None:
        return REJECTION_MSG
  
    translated = parse_output(stdout)
    if translated is None:
        return REJECTION_MSG

    return translated

def save_timing_log(script_start_time, script_end_time,
                    script_duration, run_translate_duration,
                    non_translate_duration,source_lang, target_lang, source_prob, source_method, original_text, result):
    """Save timing details to translation_agent/translation_agent_YYYYMMDDHHMM.txt"""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    log_dir = os.path.join(script_dir, "translation_agent")
    os.makedirs(log_dir, exist_ok=True)

    timestamp = script_start_time.strftime("%Y%m%d%H%M")
    log_file = os.path.join(log_dir, f"translation_agent_{timestamp}.txt")
    with open(log_file, "w", encoding="utf-8") as f:
        f.write(f"Script Start Time              : {script_start_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Script End Time                : {script_end_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Script Execute Duration         : {script_duration:.3f}s\n")
        f.write(f"Run Translate Duration          : {run_translate_duration:.3f}s\n")
        f.write(f"Duration Without Run Translate  : {non_translate_duration:.3f}s\n")
        f.write(f"Source Language            : {source_lang}\n")
        f.write(f"Target Language            : {target_lang}\n")
        f.write(f"Source Probability         : {source_prob}\n")
        f.write(f"Source Detection Method : {source_method}\n")
        f.write(f"Original Text              : \n")
        for line in original_text.splitlines():
             f.write(f"  {line}\n")
        f.write(f"Result                     : {result}\n")

    print(f"Timing log saved to: {log_file}", file=sys.stderr)

# ─── CLI entry point (for testing) ────────────────────────────

if __name__ == "__main__":
    import argparse

    script_start_time = datetime.now()
    script_start = time.time()

    parser = argparse.ArgumentParser(description="Translation agent")
    parser.add_argument("text", nargs="?", help="Text to translate, or path to a file")
    args = parser.parse_args()


    if args.text:
        input_text = args.text
        # If it looks like a file path and exists, read it
        if os.path.isfile(input_text):
            with open(input_text, "r", encoding="utf-8") as f:
                input_text = f.read().strip()
    else:
        input_text = sys.stdin.read().strip()

    if not input_text:
        print(REJECTION_MSG)
        sys.exit(0)

    timing_info = {}
    result = translate(input_text, timing_info=timing_info)
    print(result)



    # Grab source/target from timing_info (add them there in translate())
    source_lang = timing_info.get('source_lang', 'unknown')
    target_lang = timing_info.get('target_lang', 'unknown')

    source_prob = timing_info.get('source_prob', 0.0)
    source_method = timing_info.get('source_method', 'unknown')

    script_end = time.time()
    script_end_time = datetime.now()

    script_duration = script_end - script_start
    run_translate_duration = timing_info.get('run_translate_duration', 0.0)
    non_translate_duration = script_duration - run_translate_duration

    save_timing_log(
        script_start_time, script_end_time,
        script_duration, run_translate_duration,
        non_translate_duration, source_lang, target_lang, source_prob, source_method, input_text, result
    )



