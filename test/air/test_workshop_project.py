"""Files of text: which are never opened, where two of them differ, and how a change keeps their form."""
import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.workshop.project import Text, differences, secret


class Secrets(unittest.TestCase):
    def test_names(self):
        for name in (".env", ".env.local", ".envrc", "prod.env", "server.pem", "id_rsa", "id_ed25519.pub", ".npmrc", "credentials.json", "client_secret.json",
                     "secrets.yaml", "secrets/a.py", "api_key.txt", "token", "github-token.txt", "serviceAccount.json", "passwords.csv", "Credentials.TOML"):
            self.assertTrue(secret(name), name)
        for name in (".env.example", ".env.sample", "token.py", "tokenizer.json", "secrets.py", "credentials.example.json", "src/passwords.ts", "env.py",
                     "keyboard.json", "monkey.txt"):
            self.assertFalse(secret(name), name)


class Differences(unittest.TestCase):
    def test_lines(self):
        for before, now, places in (("abc", "abc", []), ("abcd", "aXcd", [(1, 2, 1, 2)]), ("abcdef", "aXcdeY", [(1, 2, 1, 2), (5, 6, 5, 6)]), ("abc", "abXc", [(2, 2, 2, 3)]), ("abc", "ac", [(1, 2, 1, 1)]),
                                    ("", "ab", [(0, 0, 0, 2)]), ("abcdef", "bcdefg", [(0, 1, 0, 0), (6, 6, 5, 6)]), ("aaa", "aaaa", [(3, 3, 3, 4)])):
            self.assertEqual(differences([*before], [*now]), places, (before, now))

    def test_a_name_in_a_thousand_places(self):
        before = [line for n in range(1000) for line in (f"def f{n}(x):", f"    return old(x) + {n}", "", "")]
        begun = time.monotonic()
        self.assertEqual(len(differences(before, [line.replace("old", "new") for line in before])), 1000)
        self.assertLess(time.monotonic() - begun, 2, "it takes milliseconds, and looking for the longest common runs took minutes")


class Forms(unittest.TestCase):
    """The bytes of a file that nobody meant to change."""

    def test_round_trip(self):
        for raw in (b"a\r\nb\r\n", b"a\nb", "\ufeffaño\r\nb".encode(), "caf\xe9 \x80\n".encode("latin-1"), b"a\r\nb\nc\r\n",
                    b"\xff\xfe" + "año\r\n".encode("utf-16-le"), b""):
            text = Text.of(raw)
            self.assertNotIn("\r\n", text.text)
            self.assertEqual(text.encode(text.text), raw)

    def test_edits_keep_the_form(self):
        text = Text.of("\ufeffa\r\nb\r\nc".encode())
        self.assertEqual(text.encode("a\nB\nc\n"), "\ufeffa\r\nB\r\nc".encode())
        mixed = Text.of(b"a\r\nb\nc\r\nd\r\n")
        self.assertEqual(mixed.encode("a\nb\nnew\nd\n"), b"a\r\nb\nnew\r\nd\r\n")

    def test_a_character_the_file_cannot_hold(self):
        with self.assertRaisesRegex(ValueError, "cp1252, which has no character “→”"):
            Text.of("caf\xe9\n".encode("cp1252")).encode("café →\n")


if __name__ == "__main__":
    unittest.main()
