#!/usr/bin/env python3
"""Google STT V2 — dual chirp_3 recognizers
   asia-south1: default (id-ID, en-US), lowest latency
   us: Cantonese retry (yue-Hant-HK), ~180ms
   Usage: google-stt.py <audio_file> [--channel whatsapp] [--type voice]
   Saves: transcripts/YYYY-MM-DD_HHMMSS_channel_type_lang.txt
"""
import json, base64, sys, os, subprocess, tempfile, argparse
from datetime import datetime, timezone, timedelta
from google.oauth2 import service_account
from google.auth.transport.requests import Request
import urllib.request, urllib.error
#from langdetect import detect, DetectorFactory
#DetectorFactory.seed = 0

import requests

import os, sys
_ta_path = os.path.expanduser("~/.openclaw/workspace/translator")  # adjust to actual path of translation_agent.py
sys.path.insert(0, _ta_path)
from translation_agent import cjk_ratio, is_indonesian, classify_source

HKT = timezone(timedelta(hours=8))

KEYTERMS = [
    # Household
    "吸塵機", "雪櫃", "洗衣機", "洗碗機", "風扇", "冷氣", "電視", 
    # Daily
    "買餸","差電","煮飯",
    # Places
    "超市", "街市",
    # Person
    "BB", "爺爺","嫲嫲", "太太",
    # Transport
    "地鐵", "巴士", "的士", "村巴",
    # Cooking method
    "煮", "炒", "蒸", "煎", "炸", "焗", "炆", "煲", "煒",
    # Cooking Preparation
    "切片", "切絲", "切粒", "剁碎", "醃", "加調味", "撈勻", "切左", "浸左", 
    # Cooking Utensil
    "鑊", "煲", "煲蓋", "鑊鏟", "隔籬", "勺", "刀", "砧板", "廚房紙", "筷子", "匙羹",
    # Cooking Ingredients
    "落油", "落鹽", "落糖", "落醬油", "生粉", "埋獻",
    # Cooking Stages
    "熱鑊", "落餸", "炒香", "收汁", "上碟",
    # Cooking rice_congee
    "煲飯", "煲粥", "粥底", "飯煲",
    # Cooking soup
    "煲湯", "湯底", "老火湯", "例湯",
    # Cooking vegetables
    "灼菜", "炒菜", "洗菜", "去水",
    # Cooking reheat
    "隔夜餸", "再翻熱", "雪一雪", "冷藏",
    # Food / Drink
    "外賣", "橙", "金菇肥牛卷", "西蘭花",
    # Baby care / health
    "奶粉", "尿片", "濕紙巾", "奶樽", "奶嘴", "沖涼", "抹身", "換片", "餵奶", "掃風",
    "發燒", "流鼻水", "咳", "痰", "出牙", "牙膠", "退燒藥", "探熱針", "睇醫生", "打針", "退熱貼", "體溫計", "蚊膏", "濕疹", "針卡", "健康院",
    # Feeding
    "營養素", "飲奶", "粥仔", "糊仔", "果蓉", "菜蓉", "肉蓉", "加固", "人奶", "配方奶", "開奶", 
    "飲水", "學飲杯", "肉碎", "魚蓉", "蛋黃", "豆腐", "叉", "刀", "筷子",
    # Sleep / Routine
    "瞓覺", "晏覺", "氹瞓", "講故仔",
    # Development
    "爬", "企", 
    # Outdoor / Gear
    "BB車", "孭帶", "揹帶", "坐車", "落公園", "曬太陽", "換季衫", "口水肩", "襪仔", "鞋仔",
    # Daily phrases
    "食飽未", 
    # Actions
    "搞掂", 
    # Code-switched
    "Email", 
    # Language
    "印尼文", "廣東話", "普通話", "英文",
    # Slang
    "睇住", "呢度", "邊度", "咁就", "是但", "整野食", 
    # Misc
    "訊息", "日曆", "意思", "指示",
]

# Recognizer definitions: (location, recognizer_name)
RECOGNIZERS = [
    ("northamerica-northeast1", "chirp3us"),     # primary: fast, Cantonese (yue-Hant-HK)
    ("asia-south1", "chirp3"),     # fallback: id-ID + en-US
]

def call_stt_elevenlabs(audio_path, api_key, language_hint=None, keyterms=None):
    """ElevenLabs Scribe — reportedly better Cantonese accuracy."""

    data = {"model_id": "scribe_v2"}
    if language_hint:
        data["language_code"] = language_hint
    if keyterms:
        data["keyterms"] = keyterms

    with open(audio_path, "rb") as f:
        resp = requests.post(
            "https://api.elevenlabs.io/v1/speech-to-text",
            headers={"xi-api-key": api_key},
            files={"file": f},
			data=data,
            timeout=30
        )
    if resp.status_code != 200:
        raise RuntimeError(f"ElevenLabs HTTP {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    text = data.get("text", "").strip()
    lang = data.get("language_code", "")
    confidence = data.get("language_probability", 0)
    return text, lang, confidence, data  # Now changed to data , not None = no full response dict

def detect_language_auto_elevenlabs(audio_path, api_key):
    """Pass 1: auto-detect — no language hint, no keyterms."""
    try:
        text, lang, confidence, data = call_stt_elevenlabs(audio_path, api_key)
        return text, lang, confidence, data
    except Exception as e:
        print(f"[ElevenLabs auto-detect: {e}]", file=sys.stderr)
        return None, None, None, None

def boost_with_language_elevenlabs(audio_path, api_key, language_hint, keyterms=None):
    """Pass 2: biased transcription with language hint + keyterms."""
    try:
        text, lang, confidence, data = call_stt_elevenlabs(
            audio_path, api_key,
            language_hint=language_hint,
            keyterms=keyterms
        )
        return text, confidence, data
    except Exception as e:
        print(f"[ElevenLabs boost: {e}]", file=sys.stderr)
        return None, None, None

def call_stt(location, recognizer, audio_b64, creds, project):
    """Call Google STT V2 and return full JSON response."""
    payload = json.dumps({
        #"config": {},
        "content": audio_b64
    }).encode()
    url = (
        f"https://{location}-speech.googleapis.com/v2/projects/{project}"
        f"/locations/{location}/recognizers/{recognizer}:recognize"
    )
    req = urllib.request.Request(url, data=payload, headers={
        "Authorization": f"Bearer {creds.token}",
        "Content-Type": "application/json"
    })
    try:
        return json.loads(urllib.request.urlopen(req, timeout=30).read())
    except urllib.error.HTTPError as e:
        body = (e.read() or b"").decode()
        try:
            msg = json.loads(body).get("error", {}).get("message", body)
        except Exception:
            msg = f"HTTP {e.code}"
        raise RuntimeError(msg)

"""
def is_chinese(text):
   # Return True if the speech is definitely Chinese.
   # Content always wins over API label — no CJK = not Chinese
    if any('\u4e00' <= c <= '\u9fff' for c in text):
        return True    # has CJK → Chinese → retry

    return False      # pure Latin script → English/Indonesian → skip retry

def is_non_chinese(text):
   # Return True if the speech is definitely NOT Chinese.
   # Content always wins over API label — no CJK = not Chinese
    if not any('\u4e00' <= c <= '\u9fff' for c in text):
        return True    # pure Latin script → English/Indonesian → retry

    return False       # has CJK → Chinese → skip retry
"""

def parse_result(resp, location, audio_duration):
    """Extract transcript + language from API response."""
    results = resp.get("results", [])
    if not results:
        return None, None, None
    r = results[0]
    alt = r.get("alternatives", [{}])[0]
    lang = r.get("languageCode")
    text = alt.get("transcript", "")
    confidence = alt.get("confidence", 0)
    return text, lang, confidence

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("audio", help="Audio file to transcribe")
    parser.add_argument("--channel", default="openclaw", help="Source channel")
    parser.add_argument("--type", default="voice", dest="msg_type", help="Message type")
    parser.add_argument("--outdir", default="transcripts", help="Output directory")
    args = parser.parse_args()

    key_file = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    project = os.environ.get("GOOGLE_STT_PROJECT")

    if not key_file or not project:
        print("ERROR: set GOOGLE_APPLICATION_CREDENTIALS and GOOGLE_STT_PROJECT", file=sys.stderr)
        sys.exit(1)

    # Convert to FLAC
    start_time = datetime.now(HKT)
    flac_file = tempfile.mktemp(suffix=".flac")
    ret = subprocess.run(
        ["ffmpeg", "-y", "-i", args.audio, "-ar", "16000", "-ac", "1",
         "-sample_fmt", "s16", flac_file],
        stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL
    )
    if ret.returncode != 0:
        print("ERROR: ffmpeg conversion failed", file=sys.stderr)
        sys.exit(1)

    try:
        creds = service_account.Credentials.from_service_account_file(
            key_file, scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        creds.refresh(Request())
        with open(flac_file, "rb") as f:
            audio_b64 = base64.b64encode(f.read()).decode()

        text = None
        lang = None
        confidence = 0
        used_recognizer = RECOGNIZERS[0]
        audio_duration = "?"
        should_boost_cantonese = False
		
		
        # ═══ Pass 1: ElevenLabs auto-detect (unbiased) ═══
        el_key = os.environ.get("ELEVENLABS_API_KEY", "your_elevenlabs_api_key_here")
        if el_key:
            try:
                text, lang, confidence, data = detect_language_auto_elevenlabs(flac_file, el_key)
                audio_duration = data.get("audio_duration_secs", "?") if data else "?"
                used_recognizer = ("scribe", "elevenlabs-auto-elevenlabs")
            except Exception as e:
                print(f"[ElevenLabs auto: {e}]", file=sys.stderr)

        # ═══ Gate: analyze Pass 1 text ═══
        if text:
            ratio = cjk_ratio(text)
            indo_prob = is_indonesian(text)
            if ratio > 0 or (lang and lang.startswith("yue")):
                # Cantonese detected → need Pass 2 with keyterms
                should_boost_cantonese = True
            elif indo_prob > 0:
                # Indonesian → Pass 1 is good, no retry
                should_boost_cantonese = False
            else:
                # Fallback to classify_source for other languages
                detected, prob, method = classify_source(text)
                should_boost_cantonese = (detected == "zh")

        # ═══ Pass 2: ElevenLabs Cantonese boost ═══
        if text and should_boost_cantonese and el_key:
            boosted_text, boosted_conf, boosted_data = boost_with_language_elevenlabs(
                flac_file, el_key, "yue", KEYTERMS
            )
            if boosted_text:
                text = boosted_text
                confidence = boosted_conf
                used_recognizer = ("scribe", "elevenlabs-boosted-elevenlabs")
                if boosted_data:
                    audio_duration = boosted_data.get("audio_duration_secs", audio_duration)

        # ═══ Fallback: Google Pass 1 chirp_3 Cantonese if ElevenLabs failed entirely ═══
        if not text:
            location, recognizer = RECOGNIZERS[0]
            resp = call_stt(location, recognizer, audio_b64, creds, project)
            audio_duration = resp.get("metadata", {}).get("totalBilledDuration", "?")
            if "error" not in resp:
                text, lang, confidence = parse_result(resp, location, audio_duration)
                used_recognizer = (recognizer, location)

        # ═══ Google Pass 2 chirp3 Indonesian pass ═══
        #if not text or (text and not should_boost_cantonese):
        if not text or (text and not should_boost_cantonese and used_recognizer[0] != "scribe"):
            if cjk_ratio(text) == 0:
                location, recognizer = RECOGNIZERS[1]
                resp2 = call_stt(location, recognizer, audio_b64, creds, project)
                if "error" not in resp2:
                    audio_duration = resp2.get("metadata", {}).get("totalBilledDuration", audio_duration)
                    t2, l2, c2 = parse_result(resp2, location, audio_duration)
                    if t2:
                        text, lang, confidence = t2, l2, c2
                        used_recognizer = (location, recognizer)

        # After both passes
        if not text:
            print("(no speech detected)")
            return

        # --- Language fallback ---
        lang_original = lang  # what the API returned (or None)

        if not lang:
            if any('\u4e00' <= c <= '\u9fff' for c in text):
                lang_original = "(api-unknown)"
                lang = "yue-Hant-HK"
            else:
                try:
                    lang_original = f"(langdetect: {detect(text)})"
                    lang_map = {"en": "en-US", "id": "id-ID",
                                "zh-tw": "yue-Hant-HK", "zh-cn": "cmn-Hans-CN"}
                    lang = lang_map.get(detect(text), detect(text))
                except Exception:
                    lang_original = "(detection-failed)"
                    lang = "auto"

        # --- Print to stdout ---
        print(text)

        # --- Save to file ---
        timestamp = datetime.now(HKT)
        os.makedirs(args.outdir, exist_ok=True)
        ts_str = timestamp.strftime("%Y-%m-%d_%H%M%S")
        ext = os.path.splitext(args.audio)[1].lstrip(".")
        filename = f"transcripts_{ts_str}.txt"
        filepath = os.path.join(args.outdir, filename)

        with open(filepath, "w", encoding="utf-8") as out:
            out.write(f"Timestamp:    {timestamp.strftime('%Y-%m-%d %H:%M:%S HKT')}\n")
            out.write(f"Started:      {start_time.strftime('%Y-%m-%d %H:%M:%S HKT')}\n")
            out.write(f"Completed:    {datetime.now(HKT).strftime('%Y-%m-%d %H:%M:%S HKT')}\n")
            out.write(f"Elapsed:      {(datetime.now(HKT) - start_time).total_seconds():.1f}s\n")
            out.write(f"Channel:      {args.channel}\n")
            out.write(f"Message type: {args.msg_type}\n")
            out.write(f"Audio file:   {os.path.basename(args.audio)}\n")
            out.write(f"Duration:     {audio_duration}\n")
            out.write(f"Language:     {lang}\n")
            out.write(f"Detected as:  {lang_original}\n")
            out.write(f"Confidence:   {confidence:.2%}\n")
            out.write(f"Recognizer:   {used_recognizer[1]}@{used_recognizer[0]}\n")
            out.write(f"{'─' * 50}\n")
            out.write(f"Transcript:   {text}\n")
            out.write(f"{'─' * 50}\n")

        print(f"[Saved: {filepath}]", file=sys.stderr)

    except RuntimeError as e:
        print(f"API error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        os.unlink(flac_file)
if __name__ == "__main__":
    main()

