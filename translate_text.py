
#!/usr/bin/env python3
"""
DeepL Translation Script
Authentication: API Key (from environment variable or file)
Usage:
  python3 deepl_translate.py <text> --target <lang>
  python3 deepl_translate.py --file <path> --target <lang>
  echo "Hello" | python3 deepl_translate.py --target zh
Examples:
  python3 deepl_translate.py "Hello world" --target es
  python3 deepl_translate.py --file document.txt --target ja
  echo "Good morning" | python3 deepl_translate.py --target fr
"""
import os
import sys
import json
import argparse
import requests
import time
from datetime import datetime

# Auth key: env var takes priority, then file
DEEPL_API_KEY_ENV = "DEEPL_API_KEY"
DEEPL_API_KEY_FILE = os.path.expanduser("~/.deepl_api_key")

# ══════════════════════════════════════════════════════════════════
# DEFAULTS — change these instead of passing arguments every time
# ══════════════════════════════════════════════════════════════════
DEFAULT_CONTEXT     = None                          # e.g. "business email"
DEFAULT_MODEL_TYPE  = "latency_optimized"            # latency_optimized | quality_optimized | prefer_quality_optimized
DEFAULT_FORMALITY   = None                           # default | more | less | prefer_more | prefer_less
DEFAULT_GLOSSARY_ID = None                           # glossary UUID (requires --source)
DEFAULT_CHANNEL     = "openclaw"                     # channel name for logging
DEFAULT_OUTDIR      = "translation"                  # output directory for logs
# ══════════════════════════════════════════════════════════════════


# ── Google → DeepL language code mapping ──────────────────────────
# Google codes that need remapping for DeepL are listed here.
# Any code not in this dict is passed through as-is (uppercased).
#
# | Language              | Google v3    | DeepL v2  | Note                      |
# |-----------------------|--------------|-----------|---------------------------|
# | Chinese (Simplified)  | zh           | ZH        | direct match              |
# | Chinese (Traditional) | zh-TW        | ZH        | DeepL has no zh-TW target |
# | Portuguese (generic)  | pt           | PT-PT     | defaults to European      |
# | Brazilian Portuguese  | pt-BR        | PT-BR     | direct match              |
# | European Portuguese   | pt-PT        | PT-PT     | direct match              |
# | English (generic)     | en           | EN-US     | defaults to American      |
# | American English       | en-US        | EN-US     | direct match              |
# | British English        | en-GB        | EN-GB     | direct match              |
# ──────────────────────────────────────────────────────────────────

# Source 和 Target need different , definition different
# For target lang (Google code → DeepL code)
TARGET_GOOGLE_TO_DEEPL = {
    "zh-tw": "ZH",
    "en": "EN-US",    # Target can uses EN-US
    "pt": "PT-PT",
}

# For source lang (Google code → DeepL code)
SOURCE_GOOGLE_TO_DEEPL = {
    "zh-tw": "ZH",
    "en": "EN",       # Source only use EN can not use EN-US
    "pt": "PT-PT",
}

def map_lang_code(code, for_source=False):
    """Map a Google-style language code to its DeepL equivalent.
   for_source=True → use SOURCE_GOOGLE_TO_DEEPL
    for_source=False → use TARGET_GOOGLE_TO_DEEPL
    Codes in GOOGLE_TO_DEEPL are remapped; everything else is uppercased."""
    lower = code.lower()

    mapping = SOURCE_GOOGLE_TO_DEEPL if for_source else TARGET_GOOGLE_TO_DEEPL

    if lower in mapping:
        mapped = mapping[lower]
        if mapped.upper() != code.upper():
            print(f"📌 Language code mapped: {code} → {mapped}")
        return mapped
    return code.upper()

def get_api_key():
    """Load DeepL API key from env var or key file"""
    key = os.environ.get(DEEPL_API_KEY_ENV)
    if key:
        return key.strip()

    if os.path.exists(DEEPL_API_KEY_FILE):
        try:
            with open(DEEPL_API_KEY_FILE, "r") as f:
                key = f.read().strip()
            if key:
                return key
        except Exception as e:
            print(f"❌ Error reading key file: {e}")
            sys.exit(1)

    print(f"❌ Error: DeepL API key not found.")
    print(f"   Set {DEEPL_API_KEY_ENV} env var or create {DEEPL_API_KEY_FILE}")
    sys.exit(1)

def get_base_url(api_key):
    """Return Pro or Free API base URL based on key suffix"""
    # DeepL Free API keys end with ":fx"
    if api_key.endswith(":fx"):
        return "https://api-free.deepl.com/v2"
    return "https://api.deepl.com/v2"

def save_translation(original_text, outdir, channel, translated_text,
                     target_lang, detected_lang=None, start_time=None):
    """Save translation details to a timestamped text file"""
    os.makedirs(outdir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    filename = os.path.join(outdir, f"translation_{timestamp}.txt")
    end_time = datetime.now()
    start_str = (datetime.fromtimestamp(start_time).strftime("%Y-%m-%d %H:%M:%S")
                 if start_time else "N/A")
    end_str = end_time.strftime("%Y-%m-%d %H:%M:%S")
    duration = end_time.timestamp() - start_time if start_time else None

    content = f"""Translation Log
================
Channel: {channel}
Timestamp: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
Translation Start: {start_str}
Translation End: {end_str}
"""
    if duration is not None:
        content += f"Translation Duration: {duration:.2f}s\n"

    content += f"""
--- Original Text ---
{original_text}

--- Translated Text ({target_lang}) ---
{translated_text}
"""
    if detected_lang:
        content += f"\nDetected Source Language: {detected_lang}"

    try:
        with open(filename, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"💾 Saved to: {filename}")
    except Exception as e:
        print(f"❌ Error saving file: {e}")

def translate_text(text, outdir, channel, target_lang, source_lang=None,
                   context=None, model_type=None, formality=None,
                   glossary_id=None):
    """Translate text using DeepL API v2"""

    api_key = get_api_key()
    base_url = get_base_url(api_key)
    url = f"{base_url}/translate"

    # Map Google codes → DeepL codes
    target_lang = map_lang_code(target_lang, for_source=False)  # target: EN-US can
    if source_lang:
        source_lang = map_lang_code(source_lang, for_source=True)  # source: must be EN

    headers = {
        "Authorization": f"DeepL-Auth-Key {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "text": [text],
        "target_lang": target_lang.upper(),
    }

    if source_lang:
        payload["source_lang"] = source_lang.upper()
    if context:
        payload["context"] = context
    if model_type:
        payload["model_type"] = model_type
    if formality:
        payload["formality"] = formality
    if glossary_id:
        if not source_lang:
            print("❌ Error: glossary_id requires source_lang to be set")
            return
        payload["glossary_id"] = glossary_id

    print("🔄 Calling DeepL...")
    print()

    start_time = time.time()

    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        result = response.json()
    except requests.exceptions.RequestException as e:
        print(f"❌ API Error: {e}")
        if hasattr(e, 'response') and e.response is not None:
            print(f"Response: {e.response.text[:500]}")
        return
    except json.JSONDecodeError:
        print("❌ Error parsing API response")
        return

    try:
        translations = result.get("translations", [])

        if not translations:
            print("❌ No translations returned")
            print("Raw response:", json.dumps(result, indent=2, ensure_ascii=False))
            return

        print("=" * 50)
        print("🌍 TRANSLATION RESULT")
        print("=" * 50)
        print()

        for i, t in enumerate(translations):
            translated = t.get("text", "")
            detected = t.get("detected_source_language", "")

            print(f"📝 Original ({len(text)} chars):")
            print("-" * 50)
            print(text)
            print()

            if detected:
                print(f"🔍 Detected source language: {detected}")
                print()

            print(f"🌐 Translated ({target_lang}):")
            print("-" * 50)
            print(translated)
            print()

            # Save to file
            save_translation(text, outdir, channel, translated,
                             target_lang, detected, start_time)
        print("=" * 50)
        print("✅ Done!")

    except Exception as e:
        print(f"❌ Error parsing results: {e}")
        print("\nRaw response:")
        print(json.dumps(result, indent=2, ensure_ascii=False))

def main():
    """Main entry point"""

    parser = argparse.ArgumentParser(
        description="Translate text using DeepL API",
        epilog="Examples:\n"
        "  python3 deepl_translate.py 'Hello world' --target es\n"
        "  python3 deepl_translate.py --file doc.txt --target ja\n"
        "  echo 'Hello' | python3 deepl_translate.py --target fr\n"
        "  python3 deepl_translate.py 'Hi' --target de --formality more\n"
        "  python3 deepl_translate.py 'Hello' --target zh --context 'business email'",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "text",
        nargs="?",
        help="Text to translate (omit if using --file or stdin)",
    )
    parser.add_argument(
        "--target", "-t",
        required=True,
        help="Target language code (e.g., ZH, ES, JA, FR, EN)",
    )
    parser.add_argument(
        "--source", "-s",
        help="Source language code (optional; auto-detects if omitted)",
    )
    parser.add_argument(
        "--file", "-f",
        help="Read text from a file instead of command-line argument",
    )
    parser.add_argument(
        "--context",
        default=DEFAULT_CONTEXT,
        help="Additional context to improve translation quality",
    )
    parser.add_argument(
        "--model-type",
        default=DEFAULT_MODEL_TYPE,
        choices=["latency_optimized", "quality_optimized", "prefer_quality_optimized"],
        help=f"DeepL model type (default: {DEFAULT_MODEL_TYPE})",
    )
    parser.add_argument(
        "--formality",
        default=DEFAULT_FORMALITY,
        choices=["default", "more", "less", "prefer_more", "prefer_less"],
        help="Formality level (supported: DE, FR, IT, ES, NL, PL, PT, JA, RU)",
    )
    parser.add_argument(
        "--glossary-id",
        default=DEFAULT_GLOSSARY_ID,
        help="Glossary ID to use (requires --source)",
    )
    parser.add_argument(
        "--channel", "-c",
        default=DEFAULT_CHANNEL,
        help=f"Channel name for logging (default: {DEFAULT_CHANNEL})",
    )
    parser.add_argument(
        "--outdir", "-o",
        default=DEFAULT_OUTDIR,
        help=f"Output directory for logs (default: {DEFAULT_OUTDIR})",
    )

    args = parser.parse_args()

    # Determine input text
    text = None

    if args.file:
        if not os.path.exists(args.file):
            print(f"❌ Error: File '{args.file}' not found")
            sys.exit(1)
        try:
            with open(args.file, "r", encoding="utf-8") as f:
                text = f.read().strip()
        except Exception as e:
            print(f"❌ Error reading file: {e}")
            sys.exit(1)
        print(f"📄 Reading from file: {args.file}")
    elif args.text:
        text = args.text
    else:
        if not sys.stdin.isatty():
            text = sys.stdin.read().strip()
        else:
            print("❌ Error: No text provided.")
            print("Supply text as an argument, via --file, or pipe via stdin.")
            print()
            print("Examples:")
            print("  python3 deepl_translate.py 'Hello' --target es")
            print("  python3 deepl_translate.py --file doc.txt --target ja")
            print("  echo 'Hello' | python3 deepl_translate.py --target fr")
            sys.exit(1)

    if not text:
        print("❌ Error: Empty text. Nothing to translate.")
        sys.exit(1)

    translate_text(
        text, args.outdir, args.channel,
        args.target, args.source,
        context=args.context,
        model_type=args.model_type,
        formality=args.formality,
        glossary_id=args.glossary_id,
    )

if __name__ == "__main__":
    main()


