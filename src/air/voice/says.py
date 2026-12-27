"""What this part tells the owner, in English and Spanish. What can be repaired says how."""
from __future__ import annotations

GET = "air voice"               # the command that calls Ears.fetch

SENTENCES = {
    "other computer": ("Hearing works on Windows and Linux with a 64-bit Intel or AMD processor; this computer is of another kind.",
                       "Escuchar funciona en Windows y Linux con un procesador Intel o AMD de 64 bits; esta computadora es de otro tipo."),
    "missing": ("I cannot hear yet: the speech recogniser is missing ({size} MB). Get it with: {command}",
                "Todavía no puedo escuchar: falta el reconocedor de voz ({size} MB). Para agregarlo: {command}"),
    "runtime": ("The speech recogniser needs a part of Windows that is missing. Install it with: winget install Microsoft.VCRedist.2015+.x64",
                "El reconocedor de voz necesita una parte de Windows que falta. Para instalarla: winget install Microsoft.VCRedist.2015+.x64"),
    "no microphone": ("There is no microphone. Connect one and try again.", "No hay ningún micrófono. Conectá uno y probá de nuevo."),
    "not allowed": ("Windows does not let programs use the microphone. "
                    "Allow it in Settings > Privacy & security > Microphone, also for desktop apps.",
                    "Windows no deja que los programas usen el micrófono. "
                    "Se permite en Configuración > Privacidad y seguridad > Micrófono, también para las aplicaciones de escritorio."),
    "in use": ("Another program is using the microphone. Close it and try again.",
               "Otro programa está usando el micrófono. Cerralo y probá de nuevo."),
    "gone": ("The microphone stopped while I was listening. Check that it is connected, and try again.",
             "El micrófono dejó de funcionar mientras escuchaba. Revisá que esté conectado y probá de nuevo."),
    "mute": ("No sound comes from the microphone. Perhaps it is muted, by a key, by a switch on it or in the sound settings.",
             "No llega ningún sonido del micrófono. Quizás está silenciado: con una tecla, con un botón o en la configuración de sonido."),
    "no recorder": ("There is no program that can record. Install one with: sudo apt install alsa-utils",
                    "No hay ningún programa que pueda grabar. Para instalar uno: sudo apt install alsa-utils"),
    "ask": ("Shall I get the speech recogniser? It understands English and Spanish, also mixed, and is {size} MB from pypi.org and huggingface.co. "
            "After that it works without the internet, and what you say never leaves this computer.",
            "¿Descargo el reconocedor de voz? Entiende español e inglés, también mezclados, y son {size} MB de pypi.org y huggingface.co. "
            "Después funciona sin internet, y lo que decís nunca sale de esta computadora."),
    "ask voice": ("Shall I get better voices for English and Spanish? They are {size} MB from github.com, and need no internet after that.",
                  "¿Descargo voces mejores para español e inglés? Son {size} MB de github.com, y después no necesitan internet."),
    "getting voice": ("Getting the voice: {done} of {size} MB", "Descargando la voz: {done} de {size} MB"),
    "got voice": ("The better voices are here. I use them from the next sentence on.",
                  "Las voces mejores ya están. Las uso desde la próxima frase."),
    "not got voice": ("The voice could not be fetched completely ({reason}).", "No se pudo descargar completa la voz ({reason})."),
    "usual voice": ("I speak with the voice of the system again.", "Vuelvo a hablar con la voz del sistema."),
    "getting": ("Getting the speech recogniser: {done} of {size} MB", "Descargando el reconocedor de voz: {done} de {size} MB"),
    "got": ("The speech recogniser is here and complete.", "El reconocedor de voz está listo y completo."),
    "not got": ("The speech recogniser could not be fetched completely ({reason}).",
                "No se pudo descargar completo el reconocedor de voz ({reason})."),
    "go on": ("Try again with: {command}. It goes on where it stopped.", "Probá de nuevo con: {command}. Sigue donde quedó."),
    "damaged": ("a file arrived damaged", "un archivo llegó dañado"),
    "full": ("the disk is full; some space has to be freed first", "el disco está lleno; primero hay que liberar espacio"),
    "removed": ("Files of the speech recogniser disappeared right after they arrived. Probably an antivirus removed them.",
                "Desaparecieron archivos del reconocedor de voz apenas llegaron. Es probable que los haya borrado un antivirus."),
    "blocked": ("Windows blocks the speech recogniser because it does not know this program.",
                "Windows bloquea el reconocedor de voz porque no conoce este programa."),
    "allow": ("What was blocked, and by what, stands in Windows Security > Protection history.",
              "Qué se bloqueó, y por qué, está en Seguridad de Windows > Historial de protección."),
    "unreachable": ("the server does not answer; is there a connection to the internet?", "el servidor no responde; ¿hay conexión a internet?"),
    "ended": ("The speech recogniser ended unexpectedly{why}.", "El reconocedor de voz se cerró de golpe{why}."),
    "again": ("Try it once more. If it goes on, {command} finds and replaces damaged files.",
              "Probá una vez más. Si sigue pasando, {command} encuentra y reemplaza los archivos dañados."),
    "slow": ("The speech recogniser does not answer. The computer may be too busy now.",
             "El reconocedor de voz no responde. Puede que la computadora esté muy ocupada."),
    "no speech program": ("There is no program that can speak. Install one with: sudo apt install espeak-ng",
                          "No hay ningún programa que pueda hablar. Para instalar uno: sudo apt install espeak-ng"),
    "no voice": ("Windows has no voice for {language}. Add one in Settings > Time & language > Speech > Add voices.",
                 "Windows no tiene una voz para {language}. Se agrega en Configuración > Hora e idioma > Voz > Agregar voces."),
    "woman": ("Woman {number}", "Mujer {number}"),
    "man": ("Man {number}", "Hombre {number}"),
    "natural woman": ("Natural, woman {number}", "Natural, mujer {number}"),
    "natural man": ("Natural, man {number}", "Natural, hombre {number}"),
    "no sound": ("The computer cannot speak now: {why}", "La computadora no puede hablar ahora: {why}"),
}
LANGUAGES = {"en": ("English", "inglés"), "es": ("Spanish", "español")}


class Say:
    def __init__(self, lang):
        self.speak(lang)

    def speak(self, lang):
        self.lang, self.column = lang, int(lang == "es")

    def __call__(self, sentence, **parts):
        return SENTENCES[sentence][self.column].format(language=LANGUAGES[self.lang][self.column], command=GET, **parts)
