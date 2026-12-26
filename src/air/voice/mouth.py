"""Speaking: reads an answer aloud, one sentence after the other, and is silent at once when it is told to.

Only what a person would read aloud is spoken: no signs of Markdown, no code, no tables and no addresses.
"""
from __future__ import annotations

from collections import deque
from contextlib import suppress
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata

from ..basics import Trouble
from .better import BREEZE, TEN_VOICES, Voices
from .better import natural as ones
from .echo import VOICE
from .says import Say
from .speaker import AIRY
from .words import HELLO, tongue, worded

SOON = 0.1                      # seconds a speaker has to be silent, before it is ended
STUCK = 10                      # seconds, and one more for each letter, after which a sentence cannot still be spoken: the loudspeaker is gone

# Windows speaks through a hidden PowerShell that stays open. It takes “7 TEXT” and answers “7” when that was spoken; “-” means silence at once,
# “~ 2” that it speaks two steps faster than usual from now on, “% 60” how loud, and “@ NAME” with which voice; without a name, or with one that is
# not there any more, with the usual one. Before “ready” it tells the voices for its language, each as “voice NAME”, a tab, and its country if that
# is not the first of REGIONS.
# The texts come through its standard input, because everybody on the computer can read a command line.
# The voices of Windows end each sentence with 0.7 s of silence. An answer that comes in this time would seem to interrupt them, so a second voice
# says the sentence into the memory, which takes a moment, and a clock that begins with the first word tells when the last one is over. It always
# speaks at full loudness, because what is almost silent counts as the end.
# Of several voices for a language the one that is spoken nearest to its owner is taken: Spanish as in Argentina, then as in the rest of America.
# System.Speech lists only the older voices, although it can speak with the newer ones just as well (Mark, Laura and Pablo, for example). “More” puts
# them into its own list, which only works from the inside; where that fails, there are the older ones. A voice of both kinds is there once.
# The newer kind crashes inside of Windows, about once in a hundred sentences, when two voices speak at the same moment. So there the second voice
# is done before the first one begins, which takes some hundredths of a second, and each choice of a voice gets a process of its own.
REGIONS = {"en": "en-US en-GB en-CA en-AU", "es": "es-AR es-UY es-419 es-MX es-US es-CO es-CL es-PE es-VE"}
SCRIPT = r"""
$plain = New-Object System.Text.UTF8Encoding($false)
$in = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), $plain)
$out = New-Object System.IO.StreamWriter([Console]::OpenStandardOutput(), $plain)
$out.AutoFlush = $true
$any = [Reflection.BindingFlags]'Instance,Static,Public,NonPublic'
function More($speaker) {
    try {
        $inside = $speaker.GetType().GetProperty('VoiceSynthesizer', $any).GetValue($speaker, $null)
        $list = $inside.GetType().GetField('_installedVoices', $any).GetValue($inside)
        $names = @($list | ForEach-Object { $_.VoiceInfo.Name })
        $kind = $speaker.GetType().Assembly.GetType('System.Speech.Internal.ObjectTokens.ObjectTokenCategory')
        $shelf = $kind.GetMethod('Create', $any).Invoke($null, @('HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices'))
        $about = [System.Speech.Synthesis.VoiceInfo].GetConstructors($any) |
            Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'ObjectToken' }
        $new = [System.Speech.Synthesis.InstalledVoice].GetConstructors($any)[0]
        foreach ($token in $kind.GetMethod('FindMatchingTokens', $any).Invoke($shelf, @($null, $null))) {
            $info = $about.Invoke([object[]]@(, $token.PSObject.BaseObject)).PSObject.BaseObject
            if ($info.Name -and $names -notcontains $info.Name -and $names -notcontains ($info.Name + ' Desktop')) {
                $list.Add($new.Invoke([object[]]@($inside, $info)).PSObject.BaseObject)
            }
        }
    } catch { }
}
function Take($one) { $voice.SelectVoice($one.VoiceInfo.Name); $ruler.SelectVoice($one.VoiceInfo.Name) }
try {
    Add-Type -AssemblyName System.Speech
    $voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $ruler = New-Object System.Speech.Synthesis.SpeechSynthesizer
    More $voice; More $ruler
    $all = @($voice.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq 'LANGUAGE' })
    $fit = $null; $regions = 'REGIONS'.Split(' ')
    foreach ($region in $regions) {
        if (-not $fit) { $fit = $all | Where-Object { $_.VoiceInfo.Culture.Name -eq $region } | Select-Object -First 1 }
    }
    if (-not $fit) { $fit = $all | Select-Object -First 1 }
    if (-not $fit) { $out.WriteLine('no voice'); exit }
    Take $fit
    foreach ($one in $all) {
        $where = ''; $region = $one.VoiceInfo.Culture.Name
        if ($region -ne $regions[0]) { try { $where = (New-Object Globalization.RegionInfo $region).NativeName } catch { } }
        $out.WriteLine('voice ' + $one.VoiceInfo.Name + [char]9 + $where)
    }
    $voice.SetOutputToDefaultAudioDevice()
    Register-ObjectEvent $voice SpeakProgress -SourceIdentifier word
    $form = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono')
    $clock = New-Object System.Diagnostics.Stopwatch
    $out.WriteLine('ready')
    $next = $in.ReadLineAsync(); $now = $null; $number = ''; $ruled = $null; $long = 0
    while ($true) {
        if ($next.Wait(20)) {
            $line = $next.Result
            if ($null -eq $line) { break }
            if ($line -eq '-') { $voice.SpeakAsyncCancelAll() }
            elseif ($line.StartsWith('~')) { $voice.Rate = $ruler.Rate = [int][Math]::Round(1.5 * [int]$line.Substring(1)) }
            elseif ($line.StartsWith('%')) { $voice.Volume = [int]$line.Substring(1) }
            elseif ($line.StartsWith('@')) {
                $name = $line.Substring(1).Trim(); $one = $all | Where-Object { $_.VoiceInfo.Name -eq $name } | Select-Object -First 1
                try { if ($one) { Take $one } else { Take $fit } } catch { Take $fit }
            }
            else {
                $number, $text = $line.Split([char[]]' ', 2)
                $clock.Reset(); Get-Event | Remove-Event
                $newer = $voice.Voice.Id.StartsWith('MSTTS_'); $long = 0; $ruled = $null
                if (-not $newer) { $now = $voice.SpeakAsync($text) }
                if ($ruler.State -eq 'Ready') {
                    $sound = New-Object System.IO.MemoryStream
                    $ruler.SetOutputToAudioStream($sound, $form)
                    if ($newer) { $ruled = New-Object System.Speech.Synthesis.Prompt $text; $ruler.Speak($ruled) }
                    else { $ruled = $ruler.SpeakAsync($text) }
                }
                if ($newer) { $now = $voice.SpeakAsync($text) }
            }
            $next = $in.ReadLineAsync()
        }
        if ($ruled -and $ruled.IsCompleted) {
            $ruled = $null; $bytes = $sound.ToArray(); $at = $bytes.Length - 2
            while ($at -gt 0 -and [Math]::Abs([int][BitConverter]::ToInt16($bytes, $at)) -lt 200) { $at -= 32 }
            if ($at -gt 0) { $long = $at / 32 + 300 }
        }
        if (-not $clock.IsRunning -and $now -and (Get-Event)) { $clock.Start() }
        $over = $long -and $clock.ElapsedMilliseconds -gt $long
        if ($now -and ($over -or $now.IsCompleted)) { $voice.SpeakAsyncCancelAll(); $now = $null; $out.WriteLine($number) }
    }
    $voice.SpeakAsyncCancelAll()
} catch { $out.WriteLine('problem ' + ($_.Exception.Message -replace '\s+', ' ')) }
"""


class Mouth:
    def __init__(self, lang="en", stop=None, speaker=None, folder=None):
        """`folder`: where the better voices are, if their owner has fetched them."""
        self.stop = stop or threading.Event()
        lang = "es" if lang == "es" else "en"
        self.speaker = speaker or (Windows if sys.platform == "win32" else Linux)(lang, Say(lang))
        if folder and (better := natural(Voices(folder), lang)):
            self.speaker = Better(self.speaker, better, lang)
        self.waiting, self.worker, self.lock = deque(), None, threading.Lock()
        self.begun = ""                     # text whose last sentence is still being written
        self.saying, self.telling, self.closed = "", threading.Lock(), False
        self.told = lambda sentence: None   # hears each sentence when it begins, and "" when there is silence; from the thread that speaks

    def ready(self):
        """"" when it can speak now, otherwise one sentence that says what is missing. The first time takes a second or two, because Windows gets its
        voice ready."""
        with self.lock:
            return self.speaker.problem()

    @property
    def busy(self):
        return self.worker is not None

    def say(self, text, more=False):
        """Reads this aloud after what is being read already. Does not wait for it. With `more` the text goes on with the next call, and a sentence
        that is not finished yet waits for its rest."""
        with self.lock:
            if self.closed:                 # nobody could silence it any more
                raise Trouble("This voice was replaced by another one.")
            if problem := self.speaker.problem():
                raise Trouble(problem)
            text = self.begun + text
            ready = finished(text) if more else len(text)
            self.begun = text[ready:]
            self.waiting += sentences(text[:ready])
            if self.waiting and not self.worker:
                self.worker = threading.Thread(target=self._work, daemon=True)
                self.worker.start()
            elif self.waiting:
                self._ahead()

    def _ahead(self):
        """Tells what comes next to a voice that needs time for a sentence, so that it makes it while it speaks. Under the lock."""
        if soon := getattr(self.speaker, "soon", None):
            soon(self.waiting[0])

    def pace(self, steps):
        """How fast it speaks from the next sentence on: 0 is usual, -4 the slowest, 4 the fastest."""
        self._hand_on("pace", steps)

    def loud(self, percent):
        """How loud from the next sentence on: 100 is usual and the loudest, 0 is silence."""
        self._hand_on("loud", max(0, min(100, round(percent))))

    def airy(self, percent):
        """How airy the better voices sound from the next sentence on, of 100. Those of the system stay as they are."""
        self._hand_on("airy", max(0, min(100, round(percent))))

    def choose(self, voice):
        """With which of voices() it speaks from the next sentence on, by its id. "" and one that is not there any more: the usual one."""
        self._hand_on("choice", voice if voice.isprintable() else "")

    def shows(self, sound):
        """`sound(rate, samples)` hears what each of the better voices is about to say, for a sign that moves with it: 16 bits, in base64."""
        for speaker in getattr(self.speaker, "each", ()):
            if isinstance(speaker, Natural):
                speaker.sound = sound

    def voices(self):
        """Those that can speak now, as [{"id", "name"}]; [] when nobody can tell. Silent. The first time may take a second or two, for which hush()
        does not have to wait, so there is no lock here."""
        return [dict(one) for one in getattr(self.speaker, "voices", list)()]

    def _hand_on(self, what, wish):
        for speaker in {self.speaker, *getattr(self.speaker, "each", ())}:
            setattr(speaker, what, wish)

    def hush(self):
        """Silence now, and nothing of what was still to come."""
        with self.lock:
            self.begun = self.saying = ""
            self.waiting.clear()
            self.speaker.cut()

    def close(self):
        """For good: another one speaks from now on."""
        self.closed = True
        self.hush()
        self.speaker.close()

    def _work(self):
        while True:
            with self.lock:
                if self.stop.is_set():
                    self.waiting.clear()
                self.saying = sentence = self.waiting.popleft() if self.waiting else ""
                if not sentence:
                    self.worker = None
            with self.telling:                      # what holds now, so that an old “silence” never comes after a new sentence
                self.told(self.saying)
            if not sentence:
                return
            with self.lock:
                if self.saying == sentence:         # nobody wanted silence in the meantime
                    self.speaker.begin(sentence)
                    if self.waiting:
                        self._ahead()
            end = time.monotonic() + STUCK + len(sentence)
            while not self.speaker.over():
                if self.stop.is_set():
                    self.hush()
                elif time.monotonic() > end:
                    getattr(self.speaker, "lost", self.speaker.close)()
                    end = time.monotonic() + STUCK + len(sentence)      # another voice may say it now
                time.sleep(0.02)


class Windows:
    pace, loud, choice = 0, 100, ""         # as its owner wants it
    sound = None                            # who is told what is about to be heard, see Mouth.shows()
    FRESH = {"~": 0, "%": 100, "@": ""}     # the same as a process has it that has just begun, by the sign that changes it

    def __init__(self, lang, say, command=None, kind="system "):
        """`kind`: with what the ids of its voices begin."""
        self.say, self.process, self.kind = say, None, kind
        self.told, self.listed = dict(self.FRESH), None     # what its process was told, and the voices for its language, as soon as they are known
        self.number, self.spoken = 0, 0     # of the last sentence that was given to it, and of the last one that is over
        self.before = 0                     # and of the last one before this process
        shell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        script = SCRIPT.replace("LANGUAGE", lang).replace("REGIONS", REGIONS[lang])
        self.command = command or [str(shell), "-NoProfile", "-NonInteractive", "-Command", script]

    def problem(self):
        if self.process and self.process.poll() is None:
            return ""
        self.close()
        try:
            self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                            creationflags=0x08000000 if sys.platform == "win32" else 0)
        except OSError as error:
            return self.say("no sound", why=error)
        greeting, self.told = queue.Queue(), dict(self.FRESH)
        self.spoken = self.before = self.number
        threading.Thread(target=self._read, args=(self.process, greeting), daemon=True).start()
        try:
            first = greeting.get(timeout=15)
        except queue.Empty:
            first = ""
        if first == "ready":
            return ""
        self.close()
        return self.say("no voice") if first == "no voice" else self.say("no sound", why=first.removeprefix("problem ") or "PowerShell")

    def voices(self):
        if self.listed is None:             # it did not speak yet; another process tells, so that nothing here has to wait for it
            other = Windows("en", self.say, self.command, self.kind)
            other.problem()
            other.close()
            self.listed = self.listed or other.listed or []
        return self.listed

    def _read(self, process, greeting):
        found = []
        for line in process.stdout:
            line = line.decode("utf-8", "replace").strip()
            if line.startswith("sound "):
                if self.sound:
                    self.sound(int(line.split()[1]), line.split()[2])
            elif line.isdigit():
                self.spoken = max(self.spoken, int(line))
            elif line.startswith("voice "):
                name, _, where = line[6:].partition("\t")
                short = re.sub(r"^Microsoft | Desktop$", "", name)
                found.append({"id": self.kind + name, "name": f"{short}, {where}" if where else short})
            else:
                if line == "ready":
                    self.listed = found
                greeting.put(line)
        process.stdout.close()
        greeting.put("")

    def begin(self, sentence):
        name = self.choice[len(self.kind):] if self.choice.startswith(self.kind) else ""
        if self.number > self.before and name != self.told["@"]:
            self.close()                    # see SCRIPT
        if not self.problem():
            self._wish({"~": self.pace, "%": self.loud, "@": name})
            self.number += 1
            self._write(f"{self.number} {sentence}")

    def _wish(self, wishes):
        """What its process does not know yet."""
        for sign, wish in wishes.items():
            if wish != self.told[sign]:
                self.told[sign] = wish
                self._write(f"{sign} {wish}")

    def over(self):
        process = self.process              # another thread may end it at this moment
        return not process or self.spoken >= self.number or process.poll() is not None

    @property
    def failed(self):
        """Whether its process ended in the middle of a sentence, and nobody wanted that."""
        return self.number > self.spoken and self.over()

    def cut(self):
        if self.over():
            return
        self._write("-")
        end = time.monotonic() + SOON
        while not self.over():
            if time.monotonic() > end:
                self.spoken = self.number   # this is no failure
                return self.close()         # without its process there is no sound for certain
            time.sleep(0.005)

    def _write(self, line):
        process = self.process
        try:
            if process:
                process.stdin.write(line.encode("utf-8", "replace") + b"\n")
                process.stdin.flush()
        except (OSError, ValueError):
            self.close()                    # it has ended; the next sentence starts it again

    def close(self):
        process, self.process = self.process, None
        if process:
            process.kill()
            process.wait()
            with suppress(OSError):
                process.stdin.close()


class Natural(Windows):
    """A better voice, in the process of speaker.py. It gets each sentence in the words that are to be said, with the language of the sentence, and
    hears of the next one early, because it needs a moment to make it. One process speaks for whoever wants its voices, because the model takes much
    memory and some seconds to load."""

    FRESH = {**Windows.FRESH, "#": "", "*": AIRY, "&": 0}
    airy = AIRY

    def __init__(self, lang, say, command, only=""):
        """`lang`: of a sentence that shows none. `only`: the single language that this voice speaks; it has no others to choose from."""
        super().__init__("en", say, command, "better ")
        self.lang, self.only, self.users, self.at = lang, only, set(), 0.0          # users: who needs the process; at: when it spoke last

    def problem(self):
        if not self.process:
            self.at = time.monotonic()
        return super().problem()

    def speaks(self, sentence):
        return not self.only or tongue(sentence, self.lang) == self.only

    def _given(self, sentence):
        """The sentence for its process, which knows then in which language and how it is to be said."""
        lang = tongue(sentence, self.lang)
        name = self.choice[len(self.kind):] if self.choice.startswith(self.kind) else ""
        self._wish({"~": self.pace, "%": self.loud, "*": self.airy, "@": name if name.isdecimal() else "", "#": lang, "&": int(bool(self.sound))})
        return worded(sentence, lang)

    def begin(self, sentence):
        if not self.problem():
            text = self._given(sentence)
            self.number += 1
            self.at = time.monotonic()
            self._write(f"{self.number} {text}")

    def soon(self, sentence):
        if self.process:
            self._write(f"+ {self._given(sentence)}")


RUNNING = {}                    # the better voices by their folders, for all who speak with them


def natural(voices, lang):
    """The better voices that are here and speak this language, the usual one first."""
    found = []
    for model in (BREEZE, TEN_VOICES) if lang == "en" else (TEN_VOICES,):
        if model in voices.some:
            only = "en" if model == BREEZE else ""
            found.append(RUNNING.setdefault(str(voices.folder / model), Natural(lang, Say(lang), voices.command(lang, model), only)))
    return found


class Better:
    """The better voices, and that of the system when its owner chose it, or when a better one fails. Then it says the same sentence once more; after
    a second failure the better one is left alone."""

    pace, loud, choice, airy = 0, 100, "", AIRY         # as its owner wants it
    MOST = 2                                # failures
    IDLE = 180                              # seconds after which a voice that nobody hears gives its memory back, while another one speaks

    def __init__(self, usual, better, lang="en"):
        self.usual, self.better, self.lang = usual, list(better), lang
        self.now = [*self.better, usual][0]
        self.lock, self.saying, self.failures = threading.RLock(), "", 0         # saying: the sentence that is not over yet

    @property
    def each(self):
        return {self.usual, *self.better, self.now}

    def problem(self, sentence=""):
        with self.lock:
            if self.over():                 # a sentence ends with the voice it began with
                self.now = self._chosen(sentence)
                if self.now is not self.usual:
                    self._leave(self.usual)
                for other in list(RUNNING.values()):
                    if other is not self.now and other.process and other.over() and time.monotonic() - other.at > self.IDLE:
                        other.close()       # each of them takes much memory
            problem = self.now.problem()
            while problem and self.now is not self.usual:
                self._leave(self.now)
                self.better.remove(self.now)
                self.now = self._chosen(sentence)
                problem = self.now.problem()
            getattr(self.now, "users", set()).add(self)
            return problem

    def _leave(self, one):
        """Ends it, unless the voice of the other language speaks with it, too."""
        users = getattr(one, "users", set())
        users.discard(self)
        if not users:
            one.close()

    def _chosen(self, sentence=""):
        """The voice for this sentence: the chosen one if it speaks its language, otherwise the first that does."""
        wanted, _, name = self.choice.partition(" ")
        if wanted == "system" and self.better:
            if name:                        # otherwise it is the usual one, whatever it is called
                if getattr(self.usual, "listed", ()) is None:
                    self.usual.problem()    # it begins, which it has to do now anyway, and tells its voices by that
                if self.choice not in [one["id"] for one in self.usual.voices()]:
                    wanted = ""
            if wanted and not self.usual.problem():
                return self.usual
        ten = [one for one in self.better if name.isdecimal() and not one.only]
        return next((one for one in (*ten, *self.better) if one.speaks(sentence or HELLO[self.lang])), self.usual)

    def voices(self):
        models = [BREEZE if one.only else TEN_VOICES for one in self.better]
        return self.usual.voices() + ones(self.lang, Say(self.lang), models)

    def _hand_on(self):
        """The better one may have spoken for another language since."""
        self.now.pace, self.now.loud, self.now.choice, self.now.airy, self.now.lang = self.pace, self.loud, self.choice, self.airy, self.lang

    def begin(self, sentence):
        with self.lock:
            if not self.problem(sentence):
                self._hand_on()
                self.saying = sentence
                self.now.begin(sentence)

    def soon(self, sentence):
        with self.lock:
            if self.saying and self.now is not self.usual and self._chosen(sentence) is self.now:
                self._hand_on()
                self.now.soon(sentence)

    def over(self):
        with self.lock:
            if not self.now.over():
                return False
            if self.saying and self.now is not self.usual and getattr(self.now, "failed", False):
                self.failures += 1
                self._leave(self.now)
                if self.failures >= self.MOST:
                    self.better.remove(self.now)
                self.now = self.usual
                if not self.usual.problem():
                    self._hand_on()
                    self.usual.begin(self.saying)
                    return self.usual.over()
            self.saying = ""
            return True

    def cut(self):
        with self.lock:
            self.saying = ""
            self.now.cut()

    def lost(self):
        """The sentence takes far too long. What ends now counts as a failure."""
        self.now.close()

    def close(self):
        with self.lock:
            self.saying = ""
            for one in self.each:
                self._leave(one)


class Linux:
    """espeak-ng, or else the speech service that most desktops have. One process for each sentence, which also gets it through its standard input."""

    pace, loud, choice = 0, 100, ""         # as its owner wants it
    # Of the ways in which espeak-ng changes its voice, two of each. The voices of the speech service are only known to that itself.
    WAYS = {"system f2": ("woman", 1), "system f4": ("woman", 2), "system m3": ("man", 1), "system m7": ("man", 2)}

    def __init__(self, lang, say, find=shutil.which):
        self.say, self.process, self.pactl = say, None, find("pactl")
        self.command = self.silence = None
        if program := find("espeak-ng"):
            self.command = [program, "-v", {"en": "en-us", "es": "es-419"}[lang], "--stdin"]
        elif program := find("spd-say"):
            self.command, self.silence = [program, "--wait", "--pipe-mode", "--language", lang], [program, "--cancel"]

    def problem(self):
        return "" if self.command else self.say("no speech program")

    def voices(self):
        known = self.WAYS if self.command and not self.silence else {}
        return [{"id": id, "name": self.say(who, number=number)} for id, (who, number) in known.items()]

    def begin(self, sentence):
        # Words in a minute, of which 175 are usual, or for the speech service a part of the way to the fastest.
        how = [] if not self.pace else ["--rate", str(15 * self.pace)] if self.silence else ["-s", str(round(175 * 1.15 ** self.pace))]
        if self.loud != 100:                # espeak-ng could be twice as loud, but then it is distorted
            how += ["--volume", str(self.loud - 100)] if self.silence else ["-a", str(self.loud)]
        if self.choice in self.WAYS and not self.silence:
            how += ["-v", f"{self.command[2]}+{self.choice.split()[1]}"]            # of two, the last one counts
        self.process = subprocess.Popen(self.command + how, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        env=self._where())
        with suppress(OSError):             # it ended at once; over() notices
            self.process.stdin.write(sentence.encode() + b"\n")
            self.process.stdin.close()

    def _where(self):
        """In a call it speaks through the loudspeaker that its microphone does not hear; see echo.Room."""
        with suppress(OSError, subprocess.TimeoutExpired):
            if self.pactl and VOICE in subprocess.run([self.pactl, "list", "short", "sinks"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                      stderr=subprocess.DEVNULL, timeout=1).stdout.decode():
                return {**os.environ, "PULSE_SINK": VOICE}
        return None

    def over(self):
        return not self.process or self.process.poll() is not None

    def cut(self):
        if self.over():
            return
        self.process.kill()
        self.process.wait()
        if self.silence:                    # the service goes on speaking when only its client is gone
            subprocess.Popen(self.silence, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    close = cut


# What is read aloud ------------------------------------------------------------------------------------------------------------------------

FENCE = re.compile(r"\s*(?:```|~~~)")
LEFT_OUT = re.compile(r"\s*(?:\||[-*_=]{3,}\s*$|\$\$|$)")               # tables, lines across the page, formulas and empty lines
HEADING = re.compile(r"\s{0,3}#{1,6}\s+(.+?)\s*#*$")
ENTRY = re.compile(r"^\s*(?:[-*+•]|\d{1,3}[.)])\s+(?:\[[ xX]\]\s+)?")
END = re.compile(r"(?:(?<=[!?…:;])[\"”»)]*\s+(?=\S)|(?<=\.)[\"”»)]*\s+(?=[^\sa-záéíóúñü]))")            # after “10 a. m.” a sentence may go on
SHORT_FORM = re.compile(r"\b(?:Mrs?|Ms|Dra?|Sra?|St|Uds?|Av|No|vs|etc|e\.g|i\.e|ej|pp?|págs?|núm|nro|tel|approx|aprox|[A-Z]|EE)\.$")


def sentences(text, longest=300):
    """The sentences to speak, without what only an eye can use."""
    parts, inside, goes_on = [], False, False
    for line in text.splitlines():
        if fence := FENCE.match(line):
            inside = not inside
        if fence or inside or LEFT_OUT.match(line):
            goes_on = False
            continue
        # A heading or an entry of a list is a part of its own, also without a full stop. The other lines of a paragraph belong together.
        if goes_on and not ENTRY.match(line):
            parts[-1] += " " + spoken(line)
        else:
            parts.append(spoken(line))
        goes_on = not HEADING.match(line)
    found = []
    for part in (" ".join(part.split()) for part in parts):
        ends = [end.end() for end in END.finditer(part) if not SHORT_FORM.search(part, 0, end.start())]
        for sentence in (part[a:b].strip() for a, b in zip([0, *ends], [*ends, len(part)])):
            while len(sentence) > longest:
                cut = max(sentence.rfind(mark, 40, longest) for mark in (", ", " ")) + 1 or longest
                found.append(sentence[:cut].strip())
                sentence = sentence[cut:].strip()
            if re.search(r"\w", sentence):
                found.append(sentence)
    return found


def finished(text):
    """How much of a text that is still being written can be read aloud: up to the last end of a sentence, an entry or a paragraph outside of code."""
    at = safe = 0
    inside = False
    for line in text.splitlines(keepends=True):
        if FENCE.match(line):
            safe = safe if inside else at
            inside = not inside
        elif not inside:
            if LEFT_OUT.match(line) or ENTRY.match(line) or HEADING.match(line):
                safe = at                   # what came before is over
            ends = [end.end() for end in END.finditer(line) if not SHORT_FORM.search(line, 0, end.start())]
            if ends or HEADING.match(line) and line.endswith("\n"):
                safe = at + (len(line) if HEADING.match(line) else ends[-1])
        at += len(line)
    return safe


def spoken(line):
    """One line without its signs."""
    if heading := HEADING.match(line):
        line = heading.group(1)
    line = ENTRY.sub("", re.sub(r"^\s*(?:>\s*)+", "", line))
    line = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", line)
    line = re.sub(r"\s*(?:\[\^?\d+\]|<?https?://\S+[^\s.,;:!?)>]>?|\bwww\.\S+[^\s.,;:!?)])", "", line)
    line = re.sub(r"\*\*|__|~~|`|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)|</?\w+[^>]*>", "", line)
    line = re.sub(r"(?<=\S)\s*(?:→|⇒|➔)\s*(?=\S)", ", ", line)           # “File → Save as”
    line = "".join(char for char in line if char == "°" or unicodedata.category(char) not in ("So", "Sk", "Cs", "Co", "Cf"))
    return re.sub(r"\s*(?:\(\s*\)|\[\s*\])", "", line)
