# -*- coding: utf-8 -*-
"""
UrbanSense-AI | Phase 6 Standalone Service — Layer 1 & 2 & 3:
Acoustic Noise / VAD Gate + Offline Faster-Whisper Arabic ASR + OOD Semantic Guard
==================================================================================
Zero web-integration dependencies. Completely standalone inside complaints_module/service/.

Pipeline inside this module:
  1. Acoustic Signal Gate (BEFORE Whisper):
       - Decodes WAV/MP3/OGG/M4A to 16 kHz mono float32 (via PyAV / soundfile — no ffmpeg.exe required)
       - Checks Duration, RMS Energy, Frame-level Speech Ratio, Zero-Crossing Rate (ZCR), and SNR (dB)
       - Rejects silence, static/white noise, and clicks before wasting CPU on Whisper!
  2. Offline Faster-Whisper ASR + Silero VAD:
       - Uses faster-whisper (int8 quantized CPU) with built-in Silero VAD neural speech detector
       - Domain initial_prompt improves Amman districts & Jordanian dialect recognition
       - Rejects low-confidence & known Whisper subtitle hallucinations ("شكراً للمشاهدة" etc.)
  3. Out-of-Domain (OOD) Semantic & Lexical Guard:
       - Uses BGE-M3 (1024-dim) max cosine similarity to Amman complaints + domain prototypes
         combined with Amman district/civic lexical verification
       - Politely deflects off-topic chatter in Jordanian Arabic BEFORE touching retrieval or Ollama!
"""

import os
import re
import time
import warnings
import numpy as np

warnings.filterwarnings("ignore")

WHISPER_HALLUCINATION_PHRASES = [
    "شكرا للمشاهده",
    "شكراً للمشاهدة",
    "اشترك في القناه",
    "اشتركوا في القناة",
    "ترجمه نانسي",
    "ترجمة نانسي",
    "سبسكرايب",
    "لا تنسوا الاشتراك",
    "موسيقى",
    "تصفيق",
    "ترجمه",
]

DOMAIN_CIVIC_KEYWORDS = {
    # MSA & Engineering
    "شكوي", "شكاوي", "بلاغ", "بلاغات", "مشكله", "مشاكل", "منطقه", "مناطق",
    "شارع", "شوارع", "طريق", "طرق", "ازمه", "ازمات", "ازدحام", "ازدحامات", "سير", "مرور",
    "مروري", "مروريه", "حادث", "حوادث", "تصادم", "تباطؤ", "كثافه", "نفق", "جسر", "دوار", "تقاطع",
    "اشاره", "اشارات", "ضوئيه", "التفافيه", "حفره", "حفر", "حفريات", "هبوط", "هبوطات", "اسفلت",
    "تعبيد", "مطبات", "مطب", "صيانه", "اناره", "اضاءه", "مصباح", "اعمده", "عمود", "كهرباء",
    "رصيف", "ارصفه", "امطار", "مطر", "شتاء", "مياه", "غرق", "منهل", "مناهيل", "مناهل", "تصريف",
    "عباره", "عبارات", "فيضان", "فيضانات", "مشاه", "دهس", "عبور", "باص", "حافله", "حافلات", "مواصلات",
    "نقل", "موقف", "تحويله", "تحويلات", "اغلاق", "اعمال", "امانه", "الامانه", "اشغال", "عمان",
    # Authentic Jordanian Dialect Slang
    "جور", "جوره", "عتمه", "ضو", "طافي", "طافيه", "خربانه", "مطفيه", "عجقه", "زحمه", "بتجلط",
    "مسكر", "مسكره", "شتا", "مي", "غرقت", "طافت", "تزفيت", "زفته", "هابطه", "مكسر", "ملان",
    "بتتاخر", "شالوا", "تقطع",
    # Major Amman Districts & Landmarks
    "صويلح", "طبربور", "طارق", "المطار", "مرج", "الحمام", "وسط", "البلد", "العبدلي", "الداخليه",
    "الجبيهه", "تلاع", "العلي", "خلدا", "وادي", "السير", "زهران", "السابع", "السادس", "الثامن",
    "الرابع", "الخامس", "بسمان", "القويسمه", "ابو", "علندا", "خريبه", "السوق", "ناعور", "سحاب",
    "ماركا", "النصر", "نصير", "شفا", "بدران", "الرشيد", "نيفين", "صافوط", "الاستقلال", "المدينه",
    "الرياضيه", "البيادر", "عبدون", "المشاغل", "الجامعه",
}


SPOKEN_FILLER_PHRASES = [
    "ان شاء الله", "يعطيك العافيه", "الله يعطيك العافيه", "السلام عليكم", "مساء الخير", "صباح الخير",
    "شو اخبارك", "شو الاخبار", "شو الاخوان", "كيف حالك", "كيفك", "شو اسمه", "شو اسمها", "عشان هيك",
    "لو سمحت", "من فضلك", "اول شي", "اول اشي", "بدي اسالك", "حابب اسالك", "حابب اسال", "حب باسال",
    "بدي اسال", "حابب اعرف", "حب باعرف", "بدي اعرف", "عندنا بالاردن", "عنا بالاردن", "في الاردن",
    "بالاردن", "يا سيدي", "يا اخوي", "يا صاحبي", "يا غالي",
]
SPOKEN_FILLER_WORDS = {
    "اسمع", "سمعني", "اهلا", "مرحبا", "هلا", "تمام", "الحمدلله", "وليش", "يعني", "صراحه", "صلاحة",
    "والله", "بالله", "طب", "طيب", "ماشي", "شوف", "حبيبي", "اخي", "باسال", "بسال", "باعرف", "حب",
    "حابب", "راتمان", "هو", "هي", "بدي",
}


def strip_conversational_fillers(text: str) -> str:
    """
    Remove spoken Jordanian greetings & hesitation fillers ('إسمع شو أخبارك... شو اسمه... صراحة حابب أعرف')
    so embeddings & retrieval focus 100% on the core citizen question!
    """
    s = norm_ar_guard(text)
    for ph in SPOKEN_FILLER_PHRASES:
        s = s.replace(norm_ar_guard(ph), " ")
    toks = [t for t in s.split() if t not in SPOKEN_FILLER_WORDS]
    cleaned = " ".join(toks).strip()
    return cleaned if len(cleaned) >= 4 else norm_ar_guard(text)


def norm_ar_guard(text: str) -> str:
    s = str(text)
    s = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", s)
    s = re.sub(r"[إأآا]", "ا", s)
    s = s.replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    # Remove Arabic punctuation (؟ ، ؛) as well as non-Arabic punctuation!
    s = re.sub(r"[\u060C\u061B\u061F]", " ", s)
    s = re.sub(r"[^\u0621-\u064A0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def decode_audio_to_16k_mono(audio_path: str) -> tuple[np.ndarray, int]:
    """Decode WAV/MP3/OGG/M4A to 16 kHz mono float32 without external ffmpeg binary."""
    ext = os.path.splitext(audio_path)[1].lower()
    if ext in (".wav", ".flac", ".ogg"):
        import soundfile as sf
        from scipy.signal import resample_poly
        from math import gcd
        audio, sr = sf.read(audio_path, dtype="float32")
        if audio.ndim > 1:
            audio = np.mean(audio, axis=1)
        if sr != 16000:
            g = gcd(16000, sr)
            audio = resample_poly(audio, 16000 // g, sr // g).astype(np.float32)
        return audio, 16000
    # Use PyAV (installed with faster-whisper) for MP3/M4A/WEBM
    import av
    container = av.open(audio_path)
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
    chunks = []
    for frame in container.decode(audio=0):
        for rframe in resampler.resample(frame):
            arr = rframe.to_ndarray()
            chunks.append(arr.reshape(-1))
    container.close()
    if not chunks:
        return np.zeros(0, dtype=np.float32), 16000
    return np.concatenate(chunks).astype(np.float32), 16000


def analyze_audio_noise_gate(audio_path: str) -> dict:
    """
    Layer 1: Fast Acoustic Signal & Noise / Silence / Static Gate (runs BEFORE Whisper).
    Measures Duration, RMS Energy, Frame-Level Speech Activity, Zero-Crossing Rate (ZCR),
    and Estimated Signal-to-Noise Ratio (SNR in dB).
    """
    t0 = time.time()
    audio, sr = decode_audio_to_16k_mono(audio_path)
    dur = len(audio) / float(sr) if sr > 0 else 0.0
    if dur < 0.45:
        return {
            "passed": False,
            "reason": "too_short",
            "reason_ar": "التسجيل الصوتي قصير جداً (أقل من نصف ثانية)، يرجى إعادة التسجيل بوضوح.",
            "duration_sec": round(dur, 2),
            "rms": 0.0,
            "snr_db": 0.0,
            "zcr": 0.0,
            "speech_ratio": 0.0,
            "latency_ms": round((time.time() - t0) * 1000, 1),
        }

    rms = float(np.sqrt(np.mean(audio ** 2) + 1e-12))
    # 20ms frames (320 samples at 16 kHz)
    frame_len = int(0.02 * sr)
    n_frames = len(audio) // frame_len
    frames = audio[: n_frames * frame_len].reshape(n_frames, frame_len)
    frame_rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    frame_zcr = np.mean(np.abs(np.diff(np.sign(frames), axis=1)) > 0, axis=1)

    # Estimate SNR: 90th percentile speech frames vs 15th percentile background floor
    p_sig = float(np.percentile(frame_rms, 90))
    p_noise = float(np.percentile(frame_rms, 15))
    snr_db = float(20.0 * np.log10((p_sig + 1e-9) / (p_noise + 1e-9)))

    # Dynamic energy threshold for speech activity
    active_thresh = max(0.012, p_noise * 2.2)
    active_mask = frame_rms > active_thresh
    speech_ratio = float(np.mean(active_mask))
    active_zcr = float(np.mean(frame_zcr[active_mask])) if np.any(active_mask) else float(np.mean(frame_zcr))
    energy_cv = float(np.std(frame_rms) / (np.mean(frame_rms) + 1e-9))  # Speech is bursty (CV > 0.45); white noise is flat (CV < 0.25)

    passed = True
    reason = "clean_speech"
    reason_ar = "إشارة صوتية واضحة ومقبولة"

    if rms < 0.005:
        passed = False
        reason = "silence"
        reason_ar = "لم يتم التقاط أي صوت (صمت تام)، تأكد من الميكروفون وحاول مرة ثانية."
    elif active_zcr > 0.34 and energy_cv < 0.32:
        passed = False
        reason = "static_white_noise"
        reason_ar = "التسجيل يحتوي على ضجيج وتشويش عالٍ بدون كلام واضح، يرجى المحاولة بمكان أهدأ."
    elif snr_db < 4.5 and energy_cv < 0.35:
        passed = False
        reason = "low_snr_noise"
        reason_ar = "مستوى الضجيج المحيط مرتفع جداً مقارنة بالصوت (SNR منخفض)، يرجى إعادة السؤال بوضوح."
    elif speech_ratio < 0.08:
        passed = False
        reason = "no_voice_activity"
        reason_ar = "لم يتم اكتشاف كلام بشري كافٍ داخل المقطع الصوتي."

    return {
        "passed": passed,
        "reason": reason,
        "reason_ar": reason_ar,
        "duration_sec": round(dur, 2),
        "rms": round(rms, 4),
        "snr_db": round(min(snr_db, 60.0), 1),
        "zcr": round(active_zcr, 3),
        "energy_cv": round(energy_cv, 3),
        "speech_ratio": round(speech_ratio, 3),
        "latency_ms": round((time.time() - t0) * 1000, 1),
    }


class OfflineWhisperEngine:
    """Layer 2: Offline Faster-Whisper Large-v3-Turbo (809M int8 CPU) with Silero VAD + Hallucination Filter."""
    def __init__(self, model_size: str = "large-v3-turbo"):
        from faster_whisper import WhisperModel
        self.model_size = model_size
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8", cpu_threads=8)
        self.domain_prompt = (
            "أهلاً، بدي أسألك عن شكاوى أمانة عمّان الكبرى في الأردن: كم منطقة مسجّل فيها شكاوى، "
            "أزمات مرورية، فيضان مناهل، حفر وجور، إنارة طريق المطار، الباص السريع، إشارات ضوئية، "
            "صويلح، طبربور، وسط البلد، خريبة السوق، مرج الحمام، زهران، الجبيهة، وادي السير."
        )

    def transcribe(self, audio_path: str) -> dict:
        audio_np, _ = decode_audio_to_16k_mono(audio_path)
        gate = analyze_audio_noise_gate(audio_path)
        if not gate["passed"]:
            return {
                "accepted": False,
                "stage_blocked": "Layer 1: Acoustic Noise/VAD Gate",
                "text": "",
                "confidence": 0.0,
                "asr_latency_sec": 0.0,
                "audio_metrics": gate,
                "message_ar": gate["reason_ar"],
            }

        t0 = time.time()
        segments, info = self.model.transcribe(
            audio_np,
            language="ar",
            beam_size=5,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 350},
            initial_prompt=self.domain_prompt,
        )
        seg_list = list(segments)
        asr_sec = time.time() - t0
        full_text = " ".join(s.text.strip() for s in seg_list).strip()
        avg_lp = float(np.mean([s.avg_logprob for s in seg_list])) if seg_list else -3.0
        no_sp = float(np.mean([s.no_speech_prob for s in seg_list])) if seg_list else 1.0
        conf = float(np.clip(np.exp(avg_lp), 0.0, 1.0))

        # Layer 2B: ASR Hallucination & Low-Confidence Guard
        norm_t = norm_ar_guard(full_text)
        if len(norm_t) < 4:
            return {
                "accepted": False,
                "stage_blocked": "Layer 2B: Empty/Unintelligible ASR",
                "text": full_text,
                "confidence": round(conf, 3),
                "asr_latency_sec": round(asr_sec, 2),
                "audio_metrics": gate,
                "message_ar": "ما قدرت أفهم الكلام من التسجيل الصوتي، جرّب تعيد السؤال بصوت أوضح.",
            }
        if any(norm_ar_guard(h) in norm_t for h in WHISPER_HALLUCINATION_PHRASES):
            return {
                "accepted": False,
                "stage_blocked": "Layer 2B: Whisper Hallucination Filter",
                "text": full_text,
                "confidence": round(conf, 3),
                "asr_latency_sec": round(asr_sec, 2),
                "audio_metrics": gate,
                "message_ar": "التسجيل فيه تشويش أو صوت خلفية غير متعلق بالشكاوى، يرجى إعادة التسجيل.",
            }
        if no_sp > 0.78 or avg_lp < -1.45:
            return {
                "accepted": False,
                "stage_blocked": "Layer 2B: Low ASR Confidence",
                "text": full_text,
                "confidence": round(conf, 3),
                "asr_latency_sec": round(asr_sec, 2),
                "audio_metrics": gate,
                "message_ar": "جودة الصوت منخفضة جداً للتعرف الدقيق، يرجى الاقتراب من الميكروفون وإعادة السؤال.",
            }

        return {
            "accepted": True,
            "stage_blocked": None,
            "text": full_text,
            "confidence": round(conf, 3),
            "avg_logprob": round(avg_lp, 3),
            "no_speech_prob": round(no_sp, 3),
            "asr_latency_sec": round(asr_sec, 2),
            "audio_metrics": gate,
            "message_ar": "تم تحويل الصوت لنص بنجاح",
        }


class OutOfDomainGuard:
    """
    Layer 3: Out-of-Domain (OOD) Semantic & Lexical Guard (runs BEFORE Retrieval & Ollama).
    Rejects off-topic chatter (football, cooking, weather abroad, greetings, ASR noise)
    using BGE-M3 semantic proximity to Amman complaints + domain lexicon safety check.
    """
    def __init__(self, doc_embs_bge: np.ndarray, cat_desc_embs_bge: np.ndarray, semantic_threshold: float = 0.56):
        self.doc_embs = doc_embs_bge / (np.linalg.norm(doc_embs_bge, axis=1, keepdims=True) + 1e-12)
        self.cat_embs = cat_desc_embs_bge / (np.linalg.norm(cat_desc_embs_bge, axis=1, keepdims=True) + 1e-12)
        self.semantic_threshold = semantic_threshold

    def check(self, text: str, query_emb_bge: np.ndarray) -> dict:
        norm_t = norm_ar_guard(text)
        tokens = norm_t.split()

        # Check Whisper subtitle hallucination even on text input
        if len(norm_t) < 5 or any(norm_ar_guard(h) in norm_t for h in WHISPER_HALLUCINATION_PHRASES):
            return {
                "in_domain": False,
                "max_doc_sim": 0.0,
                "max_proto_sim": 0.0,
                "combined_score": 0.0,
                "domain_keyword_hits": 0,
                "reason": "noise_or_too_short",
                "deflection_ar": "يا هلا فيك! ما وصلني سؤال واضح عن طرق أو خدمات عمّان؛ اكتب أو احكي مشكلتك (مثل حفر، أزمة سير، إنارة، أو تصريف أمطار) وبساعدك فوراً.",
            }

        q_vec = query_emb_bge / (np.linalg.norm(query_emb_bge) + 1e-12)
        max_doc_sim = float(np.max(self.doc_embs @ q_vec))
        max_proto_sim = float(np.max(self.cat_embs @ q_vec))

        kw_hits = 0
        for tok in tokens:
            if tok in DOMAIN_CIVIC_KEYWORDS:
                kw_hits += 1
            else:
                # handle prefixes و/ب/ال/ع/ل
                for pref in ("وال", "بال", "عال", "لل", "ال", "و", "ب", "ع"):
                    if tok.startswith(pref) and len(tok) - len(pref) >= 2 and tok[len(pref):] in DOMAIN_CIVIC_KEYWORDS:
                        kw_hits += 1
                        break

        # Combined OOD domain score: semantic peak + lexical grounding bonus
        combined = 0.55 * max_doc_sim + 0.45 * max_proto_sim + min(kw_hits * 0.05, 0.15)
        in_domain = (
            (combined >= self.semantic_threshold)
            or (kw_hits >= 2 and max_doc_sim >= 0.35)
            or (kw_hits >= 1 and combined >= 0.48)
        )

        return {
            "in_domain": bool(in_domain),
            "max_doc_sim": round(max_doc_sim, 4),
            "max_proto_sim": round(max_proto_sim, 4),
            "combined_score": round(float(combined), 4),
            "domain_keyword_hits": int(kw_hits),
            "reason": "in_domain_amman_civic" if in_domain else "out_of_domain_chatter",
            "deflection_ar": "" if in_domain else (
                "يا هلا فيك! أنا المساعد الذكي لشكاوى طرق وخدمات أمانة عمّان الكبرى بس، "
                "وسؤالك خارج موضوع الطرق والخدمات. اسألني عن أي حفرة، أزمة سير، إنارة، باص سريع، أو تصريف أمطار بعمّان وبجاوبك من البيانات الرسمية فوراً!"
            ),
        }
