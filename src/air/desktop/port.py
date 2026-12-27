"""What LAL Air needs from a computer with a screen. Each system has its own way to do it; the rest of the program sees only this.

All places are pixels of the whole desktop, counted from its top left corner. The window in front (`View.front`) is the one the work
happens in: the topmost window that is not our own terminal and not one of our drawings.
"""
from __future__ import annotations

from ..basics import Trouble


class Refused(Trouble):
    """The computer did not do it. `kind` tells the caller whether another way is worth a try."""

    def __init__(self, text, kind="failed", fix=""):
        # gone         the control or window no longer exists
        # moved        another window came to the front, so nothing more was typed or pressed
        # blocked      the system forbids it, such as a program that runs as administrator
        # unsupported  this control or this system cannot do it that way
        # timeout      the program does not answer
        # stopped      the owner stopped the work
        # failed       anything else
        super().__init__(text, fix)
        self.kind = kind


class Desktop:
    """The screen, the keyboard and the pointer of one computer. Every method may raise Refused."""

    lang = "en"                     # of the sentences in what is refused, "en" or "es"
    system = ""                     # "windows", "linux", "pretend"
    able = frozenset()              # some of: "look" (read the screen), "act" (press and type), "draw" (over the screen), "watch" (notice
    #                                 the owner's own mouse and keyboard), "behind" (work in a window that lies behind others), "answers" (tell what an
    #                                 event has made of the screen, see stir)
    notes = ()                      # what does not work here and why, in plain sentences for the owner

    def start(self, on_owner=None):
        """Begin. `on_owner(what)` is called from another thread when the owner acts: "escape", "escape twice", "mouse", "keys", "click",
        or "closed LAYER" when they close a drawing."""

    def close(self):
        """Let go of everything: held keys, drawings, watchers, helper programs."""

    def leave_alone(self, words):
        """From now on, programs and windows with one of these words in their name are neither read nor touched."""

    def mine(self):
        """The window in front right now is our own terminal. Called when the owner has just typed a request there."""

    def stop(self):
        """End the running action within a moment, let go of held keys, and refuse new ones until go()."""

    def go(self):
        """Actions are allowed again."""

    def cut(self):
        """End a `play` or a `stir` that is running, within a moment. Everything held is let go, and the next one works at once. When none is running
        it does nothing. Safe from any thread; it does not wait."""

    def idle(self):
        """Seconds since the owner last used the mouse or keyboard themselves. Large when unknown."""
        return 1000.0

    def acted(self):
        """Seconds since the owner last clicked, turned the wheel or pressed a key themselves outside of our own windows. A mouse that was only moved
        does not count. Large when unknown."""
        click = self.clicked()
        return click[2] if click else 1000.0

    def clicked(self):
        """Where the owner last pressed a mouse button themselves, and how many seconds ago: (x, y, seconds). None when unknown."""
        return None

    def pointer(self):
        """Where the owner's mouse rests: (x, y). None when that is unknown, or over a window of our own."""
        return None

    # Seeing ------------------------------------------------------------------------------------------------------------

    def screens(self):
        """[{"box": (x, y, w, h), "scale": 1.25, "main": True}]"""
        return []

    def apps(self):
        """Installed programs, as [App]."""
        return []

    def look(self, picture=0, whole=False, limit=300, part=None, window=""):
        """A View of the front window. `picture` is the longest side wanted for a picture, 0 for none; it shows the front window, or the
        whole monitor when `whole`, or of the front window only the box `part`. `limit` is the most controls to report. `window` is the id of
        another window to read instead, which may lie behind others: `View.front` is that one then, and there is no picture."""
        raise Refused("The screen cannot be read here.", "unsupported")

    def settle(self, least=0.1, most=2.0):
        """Wait until the front window stops changing. False when it was still changing at the end."""
        return True

    def reread(self, element):
        """The same control as it is now, or None when it is gone or hidden."""
        return None

    def under(self, x, y):
        """The control at a place, or None."""
        return None

    def text(self, element=None, limit=40000):
        """The whole text of a document or a field, also what is out of view; the value of an element is only its beginning. Without an element
        the text of the page or document that the front window was about at the last look, or "" when it was about none."""
        return element.value.replace("⏎", "\n") if element else ""

    def read(self, element=None, limit=400_000):
        """What text() gives, and which part of it is missing: (text, ""), (text, "end") when it goes on after so many letters, or (text, "start")
        for a terminal, of which the newest is told. After look(window=) it is the text of that window."""
        text = self.text(element, limit)
        return text, "end" if len(text) >= limit or element and text.endswith("…") else ""

    # Acting ------------------------------------------------------------------------------------------------------------

    def press(self, element, button="left", times=1, way=""):
        """Press a control. `way` is "" for the best one, "message" or "pointer" to insist. Returns the way it was done: "control" (the
        program was asked directly), "message", or "pointer" (the real mouse)."""
        raise Refused("Nothing can be pressed here.", "unsupported")

    def press_at(self, x, y, button="left", times=1):
        """Press a place with the pointer."""
        raise Refused("Nothing can be pressed here.", "unsupported")

    def put(self, element, text):
        """Replace the content of a field, or set a slider or number, through the program itself. Refused("unsupported") when it cannot."""
        raise Refused("This control cannot be filled directly.", "unsupported")

    def type(self, text):
        """Type with the keyboard into the front window. A line break is the Enter key, a tab the Tab key."""
        raise Refused("Nothing can be typed here.", "unsupported")

    def keys(self, combination, times=1):
        """A key or a combination, such as "enter" or "ctrl+shift+s"."""
        raise Refused("Nothing can be typed here.", "unsupported")

    def scroll(self, way, amount=3, element=None):
        """"up", "down", "left" or "right"; a small amount is a few lines. Within the element, or in the middle of the window."""
        raise Refused("Nothing can be scrolled here.", "unsupported")

    def drag(self, start, end):
        """From one (x, y) to another with the left button held."""
        raise Refused("Nothing can be dragged here.", "unsupported")

    def stroke(self, lines, hold=""):
        """Draw with the left button held. Each line is a list of (x, y) that the pointer goes through; between two lines the button is let go.
        `hold` is a key that is held meanwhile, such as "shift". Returns how many lines were drawn from beginning to end."""
        raise Refused("Nothing can be drawn with the pointer here.", "unsupported")

    def rest(self, *at):
        """Rest the pointer on a place without pressing, so that a hint pops up. Without a place it goes back to where the owner had it."""
        raise Refused("The pointer cannot rest here.", "unsupported")

    def snap(self, box, grid=(48, 32)):
        """Remember how a part of the front window looks now, without anything that lies over it. Returns a Snap."""
        raise Refused("Pictures of the screen cannot be compared here.", "unsupported")

    def differ(self, snap, points=(), near=4):
        """What has changed there since the Snap: a Change. For each of the points, whether something changed within `near` pixels of it."""
        raise Refused("Pictures of the screen cannot be compared here.", "unsupported")

    # The bare device (src/air/core). These four are all that a model needs which uses the computer itself: any window, any place, any program. ---

    def shot(self, screen=None, box=None, longest=1280, pointer=True):
        """A Shot (core/kinds.py) of a whole monitor as the owner sees it, every window and the taskbar included, with the pointer drawn in. `screen`
        is the number of a monitor; without one it is the one with the window that has the keyboard. `longest` is the longest side of the picture;
        0 makes none and tells only which windows there are. `box` shows only this part of the desktop, as sharp as it is on the screen, and up to
        four times as large when `longest` allows it. Private windows are painted over, and our own windows and drawings are left out. When there is
        no picture, `why` says so: a locked screen is no error."""
        raise Refused("The screen cannot be read here.", "unsupported")

    def spot(self, x=None, y=None):
        """A Spot: which window lies at this place, whichever window is in front, and which control its program reports there. Our own windows do not
        count, as they are not in the picture either. Without a place: the window and the control that have the keyboard. `element` is None when the
        program says nothing; with `late` nobody knows, because it did not answer in time. Asking again waits for the same answer."""
        raise Refused("The screen cannot be read here.", "unsupported")

    def stir(self, change=0.0, still=0.25, most=3.0, box=None):
        """Watch the screen and return a Stir. First wait up to `change` seconds for something to change, compared with the newest of the last Shot
        and the last Stir; then until nothing has changed for `still` seconds, a little longer after a small change. Together never longer than
        `most`. `box` watches only this part. A blinking caret is no change, and what goes on moving by itself is told, but not waited for. After a
        play() a helper that can compares with the screen right before its last press, key or text instead: what the way there has done, and a button
        that only looks pressed for a moment, is then no change that ends the waiting, and `effect` says what is different."""
        raise Refused("The screen cannot be watched here.", "unsupported")

    def aim(self, x, y):
        """The pointer will go to this place next, once that is allowed. What shows the owner where it goes may set off now, while it is still being
        checked, so that nobody waits for a movement. The pointer itself stays where it is, and nobody waits for an answer."""

    def play(self, events, keys_to="", over=()):
        """Send input exactly as told, one event after the other, with one clock, and return a Sent. An event is a list:
            ["move", x, y, seconds]     the pointer goes there evenly in this time; 0 is as fast as it can: at once with a button down, and
                                        else at once or in a short glide of at most 0.2 seconds
            ["push", across, down, seconds]     the mouse moves by so much, for a program that hides the pointer and turns a view with it
            ["down", button]            left, right, middle, back or forward; it stays down until "up"
            ["up", button]
            ["wheel", across, down]     notches where the pointer is; down and right are positive
            ["press", key]              one key, which stays down until "release": "a", "shift", "left", "enter", "f5"
            ["release", key]
            ["text", words]             typed at a pace that programs keep up with; a line break is Enter, a tab is Tab
            ["wait", seconds]
        `keys_to` is the id of the window that press and text are meant for: when another one has the keyboard, nothing is typed ("moved"). `over` has
        one entry for every "down" and "wheel", and for an "up" after a move: (number of the event from 0, id of the window that must lie there then,
        name of the control that must lie there, or ""). A list that lacks one of these is refused as a whole, before anything is sent.
        Before a way to another place, and before keys after a press, a helper that can waits until the last event shows on the screen, for a
        quarter of a second at most.
        Whatever happens, also a stop, a crash or the hand of the owner, every button and key that was pressed here is let go at the end. The pointer
        stays where the last event left it."""
        raise Refused("Nothing can be pressed here.", "unsupported")

    # Behind the owner's windows (src/air/core/behind.py). None of these moves the pointer, uses the keyboard or brings a window to the front. ---

    def behind(self, window, longest=0, since=0, change=0.0, most=2.0):
        """(a Shot of this window alone, with the menus and dialogs that belong to it, whatever covers them; facts about it). `window` is an id. The
        panes are only those of the window. With `since`, the number of the picture before, it is waited up to `change` seconds for something to
        change, and then until it rests. The facts: "number" of this picture, "changed" since that one, "blank" when the program draws nothing for
        such a picture, "theirs": why the owner is using this window themselves, or "", "taken": it is in front now, "above": something of it lies
        over the window in front."""
        raise Refused("Windows cannot be used from behind here.", "unsupported")

    def behind_spot(self, window, x=None, y=None):
        """As spot(), but of this window alone, as if nothing covered it. Without a place: where the keys go that behind_act() sends."""
        raise Refused("Windows cannot be used from behind here.", "unsupported")

    def behind_act(self, window, pane, what, element=None, at=None, **how):
        """One thing in the part `pane` of a window, for the element that behind_spot() told there and no other: "press" (button, times), "type" (text,
        all: in place of what the field holds), "key" (press) or "scroll" (across, down). Without a place it is for what has the keyboard there. Returns
        (the way it went, whether the window had raised itself and was put back): "control" when the program was asked, "message", or "chosen" when
        nothing was sent, because a field only has to be known for the text that follows."""
        raise Refused("Windows cannot be used from behind here.", "unsupported")

    def open(self, app):
        """Start an App."""
        raise Refused("Programs cannot be started here.", "unsupported")

    def open_place(self, address):
        """Open a file, a folder or a web address with the program the owner uses for it."""
        raise Refused("Nothing can be opened here.", "unsupported")

    def bring(self, window):
        """Bring a Window to the front. True when it really is there."""
        raise Refused("Windows cannot be changed here.", "unsupported")

    def bring_terminal(self):
        """Bring our own terminal to the front, for a question that needs an answer."""
        return False

    def shut(self, window):
        """Ask a window to close, as its × does. The program may still ask something."""
        raise Refused("Windows cannot be changed here.", "unsupported")

    def arrange(self, window, how):
        """"maximize", "minimize" or "restore"."""
        raise Refused("Windows cannot be changed here.", "unsupported")

    # Drawing -----------------------------------------------------------------------------------------------------------

    def draw(self, layer, shapes, seconds=0, grow=0, stay=False):
        """Show shapes (see canvas/shapes.py) over the screen, in place of what this layer showed before. 0 seconds: until wiped.
        Clicks go through them, except on a shape with "close": true.

        `grow`: in so many seconds they appear one after the other as if a hand made them, each in a part of the time that fits the length of its
        lines or letters; `seconds` counts from the end of that. It returns at once, and where the owner wants no animations everything is there
        at once.
        `stay`: when this layer is still there with these shapes, only its time is set anew, and what grows goes on growing."""
        raise Refused("Nothing can be drawn over this screen.", "unsupported")

    def wipe(self, layer=""):
        """Remove one layer, or everything but the layer “reminder”, which stays until its owner has seen it."""

    def measure(self, texts):
        """The size of each text as it will be drawn: [{"text", "size", "bold", "mono"}] -> [(width, height)]."""
        raise Refused("Nothing can be drawn over this screen.", "unsupported")

    def paint(self, shapes, size, back="#ffffff"):
        """The same shapes as a PNG picture instead of over the screen."""
        raise Refused("Pictures cannot be made here.", "unsupported")

    # The request bar ---------------------------------------------------------------------------------------------------

    def listen(self, keys, on_bar=None, hint="", earlier=()):
        """From now on these keys open a line to write a request in, over whatever program is in front; "" is for none. `hint` stands in the line
        while it is empty, and `earlier` are the requests that arrow up brings back. What happens is told from another thread as
        on_bar(what, text, number): "opened", "closed", "said" with a request, "answered" with the option that was chosen for a question or "" for
        none, and "open" with the file or the address that was pressed in an answer. Refused("blocked") when another program has these keys,
        "already" when a bar is running, and "failed" when they cannot be a shortcut."""
        raise Refused("There is no request bar on this system yet.", "unsupported")

    def question(self, number, text, options=(), labels=(), default="", detail=""):
        """Show a question with a button for each option, or with a line to write in when there are none. The answer is told to on_bar."""
        raise Refused("There is no request bar on this system yet.", "unsupported")

    def unask(self):
        """Take the question back."""

    def answer(self, number=0, title="", lines=(), more=False, files=(), labels=("Copy", "Copied", "Close")):
        """Show a text that can be read and copied. It never takes the keyboard. A line is a list of (words, look); a look is "", "bold", "code",
        "dim", or "item" for the sign of a list. The same number stands for the same text, written further, and without lines it goes away.
        `more`: it is still being written. `files`: [(what stands on the button, path)]. `labels`: the words for copy, copied and close."""
        raise Refused("There is no request bar on this system yet.", "unsupported")

    # The call ----------------------------------------------------------------------------------------------------------

    def call(self, on_call, lang="en", keys=""):
        """Open the window of the call. It shows what it is told and decides nothing. It never takes the keyboard from the program that is worked
        in, is no window to work in, and stays out of pictures. What the owner does there is told from another thread as on_call(what, text, number):
        "begin", "end", "mute", "unmute", "stop" (what is being done now), "written" with a request that was typed, "answered" with the option that
        was chosen for the question of this number, "open" with a file that was pressed, "log", "models", "model", "voice" (call_voices), "taste"
        with the eight numbers of another look (call_dress), and "closed". `keys` is a shortcut that begins and
        ends a call from everywhere, or "" for none."""
        raise Refused("There is no window for a call on this system yet.", "unsupported")

    def call_language(self, lang):
        """The words of the window itself in this language from now on. What it shows stays."""

    def call_dress(self, look):
        """How the window looks, the numbers of ease.LOOK. To be told before `call`, and again when the window has told another "taste": it shows that
        one already, and would come back with it after a crash. A window that has only one look needs none of this."""

    def call_voices(self, lang, entries):
        """The voices of the other language, as in call_models, for the next time that this is asked for. One of them is told as "voice" with the
        language, a space and the id without its "voice "."""

    def call_state(self, state, caption="", doing="", seconds=0, work=None):
        """What the window shows now. `state` is "loading", "ready", "listening", "hearing", "thinking", "working", "speaking", "muted", "changing"
        (to another language, and nobody listens), "ended" or "trouble". `caption` is what is being heard, said or wrong; `doing` what is being done in
        the owner's programs; `seconds` how long the call has lasted. The window goes on counting by itself. `work` is what is being done for the owner, or None: {"request", "phase": "thinking",
        "working", "nearly", "paused", "done" or "failed", "steps": [what each of them is], "marks": ["done", "failed", "now" or "next" for each],
        "at" and "of": which step of how many, 0 when nobody knows how many, "text": how it goes or ended, "then": the request after it, "seconds"}.
        """
        raise Refused("There is no window for a call on this system yet.", "unsupported")

    def call_level(self, loud):
        """How loud it is now, from 0 to 1, about ten times a second: the owner's voice while listening, LAL Air's own while speaking."""

    def call_sound(self, rate, samples):
        """What LAL Air is about to say, 16 bits in base64, so that its sign moves with every syllable. A window that cannot do this goes by the
        level."""

    def call_line(self, number, who, text, kind=""):
        """One line of the conversation. `who` is "you" or "air", `kind` is "", "done", "failed", "note" or "file" (then the text is a path that
        can be pressed). The same number writes the same line further."""

    def call_models(self, models):
        """Show the settings and models to choose from, at the button for it: [{"group", "name", "id", "on"}]. The choice is told to on_call as
        "model" with its id, and closes the menu; an entry without an id can only be read. With "under": NAME an entry stands in a submenu of that
        name, at the place of the first of them, and the name of the one that is on is shown beside it. With "kind": "range" it is a slider with
        whole numbers: "value", "least", "most", "step" and "unit", "%" or "". That leaves the menu open, and is told as "model" with the id, a space
        and the number, once: when the mouse lets go, or a moment after the last key."""

    cards = False       # whether there is a window for call_cards

    def call_cards(self, card):
        """Show a card that waits for its owner's yes in a window of its own, above all others, until this is called with None. It never takes the
        keyboard, except when they press the field for the reason. `card` is the state of approvals.Approvals, with "hears": whether an answer can be
        spoken now. A press is told to on_call as "card" with "approve", "back", "send" and the reason, "cancel", "undo", "next", "previous",
        "before", "after", "both", "less", "more" or "page", and the number of the card. The window decides nothing by itself."""

    def call_ask(self, number, text, options=(), labels=(), default="", detail="", near=None, seconds=0):
        """Show a question with a button for each option. The answer is told to on_call as "answered". With `near`, the box (x, y, width, height) of a
        button on the screen, it stands right there if it can, with a ring that runs down in so many `seconds`. True when it does. As soon as nobody
        knows any more where that button is, the question stands in the window of the call, and on_call is told "elsewhere" with its number."""

    def call_left(self, seconds, whole):
        """The question at the button waits for so many more seconds, of `whole` ones; 0: without an end. Only for one that stands there."""

    def call_unask(self, yes=False):
        """Take the question back. `yes`: it was answered so that the work goes on, and that is to be seen where the question stood."""
