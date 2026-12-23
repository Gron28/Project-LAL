"""Turns recorded speech into text. Runs in runtime/voice with its own Python, without network access.

Reads one JSON line per request and answers with one: {"lang": "es", "pcm": base64 of 16 kHz mono s16, "terms": [...]}.
"""
import base64
import json
from pathlib import Path
import sys
import time

import numpy
from moonshine_voice import Transcriber
from moonshine_voice.moonshine_api import ModelArch

MODELS = Path(sys.argv[1]) / "download.moonshine.ai/model"
RATE = 16000


def main():
    loaded = {}
    for line in sys.stdin:
        started = time.monotonic()
        try:
            request = json.loads(line)
            lang = request["lang"]
            if lang not in loaded:
                folder = max((MODELS / f"small-streaming-{lang}").iterdir())
                loaded[lang] = Transcriber(folder, ModelArch.SMALL_STREAMING)
            if request.get("pcm"):
                sound = numpy.frombuffer(base64.b64decode(request["pcm"]), numpy.int16).astype(numpy.float32) / 32768
                # Models invent words for silence, so nothing quiet reaches them.
                peak = float(numpy.sqrt(numpy.mean(sound[:len(sound) // 320 * 320].reshape(-1, 320) ** 2, axis=1)).max()) if len(sound) >= 320 else 0
                if peak < 0.004:
                    reply = {"text": "", "problem": "quiet"}
                else:
                    loaded[lang].set_keyterms([term for term in request.get("terms", []) if "," not in term][:60] or None)
                    pad = numpy.zeros(RATE // 4, numpy.float32)
                    result = loaded[lang].transcribe_without_streaming(numpy.concatenate([pad, sound, pad]).tolist(), RATE)
                    reply = {"text": " ".join(part.text.strip() for part in result.lines).strip()}
            else:
                reply = {"text": "", "problem": "loaded"}
        except Exception as error:  # one bad request must not end the listener
            reply = {"text": "", "problem": f"{type(error).__name__}: {error}"[:300]}
        print(json.dumps({**reply, "seconds": round(time.monotonic() - started, 2)}, ensure_ascii=False), flush=True)


main()
