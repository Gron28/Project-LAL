"""The recogniser, in a process of its own: sound comes in, words go out. A library that crashes or hangs here cannot take the conversation with it.

ears.py starts it with the library and the folder of the model. One JSON object per line, both ways:
  {"do":"sound","pcm":BASE64}     16 kHz, mono, 16 bits; more of the line that is being spoken
  {"do":"look"}                   a short silence: write down now what was said so far
  {"do":"line","loud":30000}      the line is over, and after so many samples only silence came:
                                  {"event":"line","line":1,"text":"…","voice":1.2,"heard":32000}
  {"do":"drop"}                   it was nothing: begin again
  {"do":"before","pcm":BASE64}    what the owner said last, up to a quarter of a second after its last loud moment; every line is also heard
                                  after it, because the model understands a short sentence far better when it knows the voice
  {"do":"wake"}                   somebody listens from now on; sound will follow
  {"do":"rest"}                   nobody listens now
Before that comes {"event":"ready"}, in between {"event":"part","line":1,"text":"…","voice":0.8,"heard":16000}, and {"event":"problem","text":"…"}
when it cannot go on. “voice” says for how many seconds there was a voice in the line, “heard” how many samples of it were looked at.
It ends when the program ends, and after some minutes of rest. Written for sherpa-onnx 2.0.4; its C interface is described in its c-api.h.
"""
from array import array
import base64
import ctypes
import json
import os
import queue
import sys
import threading
import time

RATE = 16000
PASS = RATE // 4                # so much new sound is worth another look
SETTLE = array("h", bytes(RATE * 2 * 2 // 5))       # silence after the sound, or the last word may be missing
APART = array("h", bytes(RATE * 2 * 3 // 10))        # silence between the last sentence and this one
LATE = 0.2                      # seconds after the last sentence in which the model may still write its full stop
IDLE = 300                      # seconds of rest, after which the memory is given back
WINDOW = 512                    # samples that the detector of voices takes at a time


KINDS = {"p": ctypes.c_char_p, "i": ctypes.c_int32, "f": ctypes.c_float}


def shape(**fields):
    """A structure of C. A field is one letter of KINDS, several of them for a structure in it, or a structure that was made here."""
    inside = lambda form: form if not isinstance(form, str) else KINDS[form] if len(form) == 1 else shape(**{f"a{i}": kind for i, kind in enumerate(form)})
    return type("Shape", (ctypes.Structure,), {"_fields_": [(name, inside(form)) for name, form in fields.items()]})


# As in c-api.h of the library. Everything that is not used here stays zero, but its place has to be right.
Model = shape(transducer=shape(encoder="p", decoder="p", joiner="p"), paraformer="p", nemo_ctc="p", whisper="ppppiii", tdnn="p", tokens="p",
              num_threads="i", debug="i", provider="p", model_type="p", modeling_unit="p", bpe_vocab="p", telespeech_ctc="p", sense_voice="ppi",
              moonshine="ppppp", fire_red_asr="pp", dolphin="p", zipformer_ctc="p", canary="ppppi", wenet_ctc="p", omnilingual="p", medasr="p",
              funasr_nano="ppppppiffipip", fire_red_asr_ctc="p", qwen3_asr="ppppiiffip", cohere_transcribe="pppii", w2v_bert_ctc="p", kaldi="p")
Hearing = shape(rate="i", features="i", model=Model, lm="pf", decoding_method="p", max_active_paths="i", hotwords_file="p", hotwords_score="f",
                rule_fsts="p", rule_fars="p", blank_penalty="f", homophones="ppp", graph="pi")
Detector = shape(model="p", threshold="f", min_silence="f", min_speech="f", window="i", max_speech="f")
Voice = shape(silero=Detector, rate="i", num_threads="i", provider="p", debug="i", ten=Detector)


def load(path):
    library, thing, number, samples = ctypes.CDLL(path), ctypes.c_void_p, ctypes.c_int32, ctypes.POINTER(ctypes.c_float)
    for name, gives, *takes in (("CreateOfflineRecognizer", thing, ctypes.POINTER(Hearing)), ("CreateOfflineStream", thing, thing),
                                ("AcceptWaveformOffline", None, thing, number, samples, number), ("DecodeOfflineStream", None, thing, thing),
                                ("GetOfflineStreamResultAsJson", thing, thing), ("DestroyOfflineStreamResultJson", None, thing),
                                ("DestroyOfflineStream", None, thing), ("CreateVoiceActivityDetector", thing, ctypes.POINTER(Voice), ctypes.c_float),
                                ("VoiceActivityDetectorAcceptWaveform", None, thing, samples, number),
                                ("VoiceActivityDetectorDetected", number, thing), ("VoiceActivityDetectorClear", None, thing),
                                ("VoiceActivityDetectorReset", None, thing)):
        function = getattr(library, "SherpaOnnx" + name)
        function.argtypes, function.restype = takes, gives
        setattr(library, name, function)
    return library


def floats(samples):
    return (ctypes.c_float * len(samples))(*[sample / 32768 for sample in samples])


class Recogniser:
    def __init__(self, library, folder):
        at = lambda name: os.path.join(folder, name).encode()
        self.library = library
        wish = Hearing(rate=RATE, features=80, decoding_method=b"greedy_search")
        wish.model.transducer.encoder, wish.model.transducer.decoder = at("encoder.int8.onnx"), at("decoder.int8.onnx")
        wish.model.transducer.joiner, wish.model.tokens = at("joiner.int8.onnx"), at("tokens.txt")
        wish.model.model_type, wish.model.provider, wish.model.num_threads = b"nemo_transducer", b"cpu", min(2, os.cpu_count() or 1)
        self.model = library.CreateOfflineRecognizer(ctypes.byref(wish))
        voice = Voice(silero=Detector(at("silero_vad.onnx"), 0.4, 0.1, 0.06, WINDOW, 60), rate=RATE, num_threads=1, provider=b"cpu")
        self.detector = library.CreateVoiceActivityDetector(ctypes.byref(voice), 60)
        if not self.model or not self.detector:
            raise RuntimeError("the model cannot be loaded")
        self.before = array("h")            # the last sentence of the owner

    def start(self):
        self.sound, self.looked, self.voiced = array("h"), 0, 0
        self.library.VoiceActivityDetectorReset(self.detector)
        self.library.VoiceActivityDetectorClear(self.detector)

    def add(self, samples):
        self.sound.extend(samples)

    def remember(self, samples):
        self.before = samples

    def look(self, thorough=True):
        """What was said, and for how many seconds there was a voice. The model hears the whole line anew each time, which takes a tenth or a fifth of a
        second, and lets it understand the first words better when it knows the rest."""
        while self.looked + WINDOW <= len(self.sound):
            self.library.VoiceActivityDetectorAcceptWaveform(self.detector, floats(self.sound[self.looked:self.looked + WINDOW]), WINDOW)
            self.looked += WINDOW
            self.voiced += WINDOW * bool(self.library.VoiceActivityDetectorDetected(self.detector))
        voice = round(self.voiced / RATE, 2)
        if not voice:                   # without a voice there are no words either, only the noise that a model takes for some
            return "", voice
        return self.best(self.before if thorough else None, self.sound), voice

    def best(self, before, sound):
        """The words of `sound`, heard alone and heard after `before`; those count of which the model is surer. In another language than this one,
        or from somebody else, what came before can mislead it."""
        alone = self.words(array("h"), sound)
        return (max(alone, self.words(before, sound), key=lambda found: found[1]) if before else alone)[0]

    def words(self, before, sound):
        """The words of `sound`, which the model hears after `before`, and how sure it is of them."""
        after = len(before) / RATE + LATE if before else 0.0
        sound = (before + APART if before else before) + sound + SETTLE
        stream = self.library.CreateOfflineStream(self.model)
        try:
            self.library.AcceptWaveformOffline(stream, RATE, floats(sound), len(sound))
            self.library.DecodeOfflineStream(self.model, stream)
            found = self.library.GetOfflineStreamResultAsJson(stream)
            try:
                heard = json.loads(ctypes.string_at(found).decode("utf-8", "replace")) if found else {"text": "", "tokens": [], "timestamps": []}
            finally:
                self.library.DestroyOfflineStreamResultJson(found)
        finally:
            self.library.DestroyOfflineStream(stream)
        if not before:
            text = heard["text"].strip()
        else:
            text = "".join(token for token, when in zip(heard["tokens"], heard["timestamps"]) if when >= after).strip().lstrip(".,;:?! ")
        sure = [one for one, when in zip(heard.get("ys_log_probs", ()), heard.get("timestamps", ())) if when >= after]
        return text, sum(sure) / len(sure) if text and sure else -99.0


def serve(recogniser, inbox, tell):
    line, heard, fresh, asked, lately, rest = 1, 0, 0, False, 0.0, IDLE
    seen, text, voice = 0, "", 0.0
    recogniser.start()
    while (wish := inbox.get(timeout=rest)) is not None:
        what = wish["do"]
        if what == "sound":
            samples = array("h", base64.b64decode(wish["pcm"]))
            recogniser.add(samples)
            heard, fresh = heard + len(samples), fresh + len(samples)
        elif what == "look":
            asked = True
        elif what == "before":
            recogniser.remember(array("h", base64.b64decode(wish["pcm"])))
        elif what == "wake":
            rest = None
        elif what == "rest":
            rest = IDLE
        else:
            if what == "line":
                if seen < min(heard, wish.get("loud", heard)):
                    seen, (text, voice) = heard, recogniser.look()
                tell(event="line", line=line, text=text, voice=voice, heard=heard)
            line, heard, fresh, asked, seen, text, voice = line + 1, 0, 0, False, 0, "", 0.0
            recogniser.start()
        # A slow or busy computer looks less often instead of falling behind: everything that waits is taken first, and looks that nobody asked for
        # take no more than a third of the time.
        if (asked and seen < heard or fresh >= max(PASS, 3 * lately * RATE)) and inbox.empty():
            started, fresh, thorough, asked = time.perf_counter(), 0, asked, False
            text, voice = recogniser.look(thorough)
            lately = time.perf_counter() - started
            tell(event="part", line=line, text=text, voice=voice, heard=heard)
            if thorough:
                seen = heard


def awake():
    """Windows saves power with programs that have no window, which makes the recogniser five times slower. Not with this one."""
    if sys.platform == "win32":
        kernel, state = ctypes.WinDLL("kernel32"), (ctypes.c_ulong * 3)(1, 1, 0)        # the version, the speed, and that it is not to be held back
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetProcessInformation(ctypes.c_void_p(kernel.GetCurrentProcess()), 4, state, ctypes.sizeof(state))


def main():
    inbox, out = queue.Queue(), os.fdopen(os.dup(1), "wb")
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)        # what the library itself prints must not get between the answers

    def tell(**data):
        out.write(json.dumps(data).encode() + b"\n")
        out.flush()

    def read():
        # On a thread of its own from the first moment, so that no sound is lost while the model is loaded or thinks.
        for text in sys.stdin.buffer:
            inbox.put(json.loads(text))
        inbox.put(None)

    threading.Thread(target=read, daemon=True).start()
    awake()
    try:
        recogniser = Recogniser(load(sys.argv[1]), sys.argv[2])
        tell(event="ready")
        serve(recogniser, inbox, tell)
    except queue.Empty:
        return
    except (OSError, RuntimeError, AttributeError) as error:
        tell(event="problem", text=f"{type(error).__name__}: {error}"[:300])


if __name__ == "__main__":
    main()
    os._exit(0)             # the usual way out would wait for the thread that reads
