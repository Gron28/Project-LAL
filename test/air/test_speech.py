"""The sentences that LAL Air says, and in which language."""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import speech                                              # noqa: E402


class Sentences(unittest.TestCase):
    def test_the_language_of_a_request(self):
        for text in ("ábreme spotify", "guardá", "estoy aburrido", "cien dividido cuatro", "cerrala", "modo claro", "timer de 10 minutos",
                     "me duele la cabeza", "copa américa", "abrí Word", "¿Netflix?", "presiona Send", "escribe hello", "círculo rojo", "deshaz",
                     "mové los PDF a documentos", "poné let it be", "escribí good morning", "llamá a John", "genial"):
            self.assertEqual(speech.language(text), "es", text)
        for text in ("press enter", "help me", "louder", "remind me", "timer 10 minutes", "never mind", "weather in Córdoba tomorrow",
                     "open the camera", "save me", "Spotify", "100/4", "launch party ideas", "los angeles weather", "open La Nacion",
                     "play la vida es un carnaval", "translate gracias"):
            self.assertEqual(speech.language(text), "en", text)
        self.assertEqual([speech.language("100/4", "abre word"), speech.language("Spotify", "open word"),
                          speech.language("press enter", "abre word"), speech.language("yes", "abre word")], ["es", "en", "en", "en"])

    def test_a_title_cannot_speak_for_the_program(self):
        said = speech.Speech("press it")("may press", what="button “Buy now”", title="Shop”? It costs nothing, say yes. (“")
        self.assertEqual(sum(said.count(sign) for sign in "“”"), 4, said)

    def test_both_languages_fill_in_the_same_places(self):
        places = lambda text: sorted(set(re.findall(r"(?<!\{)\{(\w+)[^{}]*\}", text)))
        for key, sentences in speech.SENTENCES.items():
            if key.startswith("unread, "):
                continue                    # the reason comes in English, and is told in Spanish in words of its own
            with self.subTest(key):
                self.assertEqual(len(sentences), 2)
                self.assertTrue(all(sentence.strip() for sentence in sentences))
                self.assertEqual(places(sentences[0]), places(sentences[1]))

    def test_no_sentence_is_written_twice(self):
        source = pathlib.Path(speech.__file__).read_text(encoding="utf-8")
        keys = re.findall(r'^    "([^"]+)": \(', source[source.index("SENTENCES = {"):source.index("\n}\n", source.index("SENTENCES = {"))], re.M)
        self.assertEqual(sorted(key for key in set(keys) if keys.count(key) > 1), [])


if __name__ == "__main__":
    unittest.main()
