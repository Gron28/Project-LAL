"""The tool `behind`: work in a window that lies behind those of the owner, who goes on with their own mouse, keyboard and front window.

What is done there is asked of the program itself or comes to its control as a message (desktop/windows/behind.cs). Not every program takes that, so
after each act the window is compared with how it was, and when nothing changed that is told. There is no other way from here: never the real mouse,
and no window comes to the front.

The brake is the same one that judges the real mouse. For a window behind it only looks at another desk, Back, on which that window lies alone: so a
“Send” is asked about here exactly as it is in front.
"""
from __future__ import annotations

from dataclasses import replace

from . import gestures
from .brake import RISKS
from .device import fit
from .kinds import Answer, Sent
from ..desktop.port import Refused

CLICKS = {"left_click": ("left", 1), "double_click": ("left", 2), "right_click": ("right", 1)}
NEEDS = {**{name: ("coordinate",) for name in CLICKS}, "type": ("text",), "key": ("text",), "scroll": ("coordinate", "scroll_direction")}
MOST = 20                       # actions of one call: each of them is looked at by itself
LANDS = {"change": 0.8, "most": 2.5}        # seconds that a program gets to show something, and to come to rest
WRITTEN_IN = ("field", "text area", "document", "number", "cell", "terminal")
MANY_LINES = ("document", "text area")      # here a line break is a letter like the others
WAYS = {"control": "asked the program", "message": "sent as a message", "chosen": "the next text goes there"}
INSTEAD = "use computer, which needs the owner's screen"
# It may have been done all the same: a program can take a press and show nothing. Whoever repeats that sends a letter twice.
TAKEN = "The program took it, but nothing in the window changed. Find out with read or a new look what came of it, before you do it again in any way"
NOTHING = ("Nothing in the window changed: this program does not seem to take this from behind, or it does not show it. Make sure that it was not done, "
           f"and then {INSTEAD}")


class Back:
    """The desk as the brake sees it while it judges something behind: this window lies alone on it, with its own menus and dialogs."""

    def __init__(self, desk, window):
        self.desk, self.window, self.mind = desk, window, {}        # mind: what the brake keeps about this window, see Brake.elsewhere
        self.shown = None                   # the picture that the places of the model belong to
        self.steals = False                 # its program came to the front by itself
        self.chosen = None                  # (place, key) of a field that takes a text without having the keyboard, once the model has clicked it

    def shot(self, longest=0, **_):
        return self.desk.behind(self.window)[0]

    def spot(self, x=None, y=None):
        if x is None and self.chosen:
            there = self.desk.behind_spot(self.window, *self.chosen[0])
            if there.element and there.element.key == self.chosen[1]:
                return replace(there, at=None)
            self.chosen = None
        return self.desk.behind_spot(self.window, x, y)

    def look(self, window="", **more):
        return self.desk.look(window=window or self.window, **more)


def BEHIND(box):
    from .tools import SPEAKS, WAYS as TURNS, Tool, Wrong, _object, _pane, named
    desk, brake, backs = box.device.desk, box.brake, {}

    def clear():
        """Waits while the owner holds the work. False when they said something new: then what was done already still has to be told."""
        try:
            box._clear()
            return True
        except Wrong:
            return False

    def picture(back, **more):
        """(Shot, facts): how the window looks, no larger than the model sees it."""
        shot = back.shown or back.shot()
        longest = max(fit(*shot.area[2:], box.device.edge, box.device.most)) if min(shot.area[2:]) > 0 else 1000
        return desk.behind(back.window, longest, **more)

    def understood(given, seen):
        """[(number, name, events, means, risk, words)] with places of the desktop. Raises Wrong before anything is done."""
        steps = []
        for number, one in enumerate(given, 1):
            name, text = one["action"], str(one.get("text") or "")
            missing = [key for key in NEEDS[name] if one.get(key) is None]
            if missing:
                raise Wrong(f"action {number}, {name}, needs {' and '.join(missing)}")
            try:
                at = seen.desktop(*box.profile.place(one["coordinate"], seen.size)) if one.get("coordinate") else None
                if name in CLICKS:
                    events = gestures.click(at, *CLICKS[name])
                elif name == "scroll":
                    across, down = TURNS[one["scroll_direction"]]
                    amount = max(1, min(30, round(one.get("scroll_amount") or 3)))
                    events = gestures.wheel(at, across * amount, down * amount)
                elif name == "key":
                    if len(gestures.keys(text)) > 1:
                        raise Wrong(f"action {number}: only single keys reach a window from behind, and {text} is a combination. Use a button or a "
                                    f"menu of the window, or {INSTEAD}")
                    events = gestures.press(text)
                else:
                    if at:
                        steps.append((number, "left_click", gestures.click(at), "", "", ""))
                    events = gestures.press("ctrl+a") * bool(one.get("replace")) + (gestures.press("delete") if not text else [["text", text]])
            except ValueError as error:
                raise Wrong(f"action {number}, {name}: {error}") from None
            steps.append((number, name, events, str(one.get("target") or ""), str(one.get("risk") or ""), text))
        return steps

    def moved(back, now):
        """The picture that the model knows, at the place where the window is by now. None when it is another size: then its places are worth
        nothing."""
        old = back.shown
        if not old or not old.picture:
            return None
        was, there = (next((p.window.box for p in shot.panes if p.window.id == back.window), None) for shot in (old, now))
        if not was or not there or was[2:] != there[2:]:
            return None
        across, down = there[0] - was[0], there[1] - was[1]
        if across or down:
            shift = lambda place: (place[0] + across, place[1] + down, *place[2:])
            back.shown = old = replace(old, area=shift(old.area), panes=[replace(p, window=replace(p.window, box=shift(p.window.box)))
                                                                         for p in old.panes])
        return old

    def acts(back, passed, name, state):
        """Does what the brake let through, and returns how, in words. `state` keeps between two parts of a text whether all of the field goes."""
        first = passed.acts[0]
        if name in CLICKS:
            button, times = CLICKS[name]
            back.chosen = None
            way, _ = desk.behind_act(back.window, first.spot.pane.window.id, "press", first.spot.element, first.at, button=button, times=times)
            if way == "chosen" and first.spot.element:
                back.chosen = first.at, first.spot.element.key
            return way, first.spot
        if name == "scroll":
            across, down = next(event[1:3] for event in passed.events if event[0] == "wheel")
            return desk.behind_act(back.window, first.spot.pane.window.id, "scroll", first.spot.element, first.at, across=across, down=down)[0], first.spot
        way, last = "", None                    # last: a text that is not sent yet, because the next one may go on from it

        def write():
            nonlocal way, last
            if last:
                pane, element, place, letters = last
                way, last = desk.behind_act(back.window, pane, "type", element, place, text=letters, all=bool(state.pop("all", False)))[0], None

        for act in passed.acts:
            spot, keys = act.spot, set(act.keys)
            element, pane = spot.element, spot.pane.window.id
            role = element.role if element else ""
            place = back.chosen[0] if back.chosen else brake.place[1] if act.hidden and brake.place and brake.place[0] == pane else None
            if keys == {"ctrl", "a"}:
                state["all"] = True
                continue
            letters = act.text if act.kind == "text" else "" if state.get("all") and keys == {"delete"} else None
            if letters is None and role in MANY_LINES and keys in ({"enter"}, {"tab"}):
                letters = "\n" if keys == {"enter"} else "\t"
            if letters is not None and not element:
                raise Refused("Nobody knows which field has the keyboard in this window. Say the coordinate of the field with the text.", "failed")
            if letters is not None and last and (last[0], last[1].key) == (pane, element.key):
                last = *last[:3], last[3] + letters
                continue
            write()
            if letters is None and back.chosen:         # the key would meet whatever has the keyboard there, and that is not what was judged
                raise Refused("This program takes keys only from the real keyboard. A text for the field can be written.", "unsupported")
            if letters is None:
                way = desk.behind_act(back.window, pane, "key", element, place, press=next(iter(keys)))[0]
            else:
                last = pane, element, place, letters
        write()
        return way or "chosen", passed.acts[-1].spot       # only the old text was marked: the new one comes with the next part

    def other(back, act):
        """Whether the control says of itself that it changed. Some programs draw late, or not at all, while they are covered."""
        was = act.spot.element
        try:
            now = was and back.spot(*(act.at or ())).element
        except Refused:
            return False
        return bool(now) and now.key == was.key and (now.value, now.states - {"focused"}) != (was.value, was.states - {"focused"})

    def one(back, name, events, means, risk, seen, now):
        """One action. Returns (what was done, why it goes no further, facts, the newest look)."""
        left, state, done, latest = events, {}, "", now
        while left:
            with brake.elsewhere(back):
                passed = brake.check(left, seen, means, risk)
                if box.interrupted():
                    return done, SPEAKS, latest
                if not passed.ok:
                    return done, passed.text or "it was refused", latest
                if not clear():
                    return done, SPEAKS, latest
                try:
                    way, spot = acts(back, passed, name, state)
                except Refused as refused:
                    brake.sent(passed, Sent(0, len(passed.events), "refused", str(refused)))
                    if refused.kind == "stopped":
                        raise
                    more = f" To do it all the same, {INSTEAD}." if refused.kind == "unsupported" else ""
                    return done, f"{refused} {refused.fix}".strip() + more, latest
                brake.sent(passed, Sent(len(passed.events), len(passed.events)))
            what = spot.element.called() if spot.element and spot.element.name else "this place"
            done = f"{name} on {what} ({WAYS.get(way, way)})" if name in CLICKS or name == "scroll" else f"{name} into {what} ({WAYS.get(way, way)})"
            box._note("behind", window=back.window, action=name, way=way, on=what)
            shot, facts = latest = picture(back, since=latest[1]["number"], **(LANDS if way != "chosen" else {}))
            left = passed.rest
            if facts["taken"]:
                back.steals = True
                return done, "The program brought its window to the front by itself, over what the owner is doing. Leave it alone and tell them", latest
            # A field that was asked has told its new text already, see Write() of the helper.
            settled = way == "chosen" or name == "type" and way == "control" or name == "left_click" and spot.element and spot.element.role in WRITTEN_IN
            if not facts["changed"] and not settled and not other(back, passed.acts[-1]):
                return done, TAKEN if way == "control" else NOTHING, latest
            if passed.asked and left:
                return done, "The owner was asked first, so look again before you go on", latest
        return done, "", latest

    def run(given):
        pane = _pane(box, given["window"])
        if pane.higher:
            raise Wrong("this program runs with higher rights, so only the owner can operate it")
        back = backs.setdefault(pane.window.id, Back(desk, pane.window.id))
        shot, facts = now = picture(back)
        blank = "Its program draws nothing for a picture from behind, only one flat colour." * bool(facts["blank"])
        blank = " ".join(filter(None, [blank, shot.why]))
        wanted = given.get("actions") or []
        if not wanted:
            back.shown = shot
            return Answer([" ".join(filter(None, [f"{named(pane)}, alone, as it is behind the others. Places in it belong to behind and not to "
                "computer.", blank])), shot.picture])
        if facts["theirs"]:
            return Answer([f"Nothing was done: {facts['theirs']} Wait until they work somewhere else, or {INSTEAD} if they want that."], ok=False)
        if back.steals:
            return Answer([f"Nothing was done: this program comes to the front when it is used from behind. Tell the owner, or {INSTEAD}."], ok=False)
        seen = moved(back, shot)
        if not seen:
            back.shown = shot
            return Answer([f"Nothing was done: places belong to the last picture of this window as it is now. Here it is. {blank}".strip(), shot.picture],
                          ok=False)
        steps, did, why, changed, over, number = understood(wanted, seen), [], "", False, facts["above"], 0
        for number, name, events, means, risk, words in steps:
            if not clear() or box.interrupted():
                why = SPEAKS
                break
            told = {"type": "core type", "key": "core key", "scroll": "core scroll"}.get(name, "core press" if means else "core press there")
            box._told(box.say(told, what=" ".join((words or means).split())[:60]))
            done, why, now = one(back, name, events, means, risk, seen, now)
            did += [done] if done else []
            changed = changed or now[1]["changed"]
            if why:
                break
        box.short = bool(why)
        shot, facts = now
        texts = [f"Done behind the owner's windows: {'; '.join(did)}." if did else "Nothing was done."]
        if why:
            texts.append(f"{f'It ended at action {number} of {len(wanted)}: ' if len(wanted) > 1 else ''}{why[:1].upper()}{why[1:].rstrip('.')}.")
        if facts["above"] and not over:
            texts.append("What it opened lies over the owner's window now.")
        if len(shot.panes) > len(seen.panes):
            texts.append("It opened something: a menu or a question, which is in the picture.")
        texts.append(blank if shot.why in blank else f"{blank} {shot.why}".strip())
        fresh = changed or not did
        back.shown = shot if fresh else back.shown
        return Answer([" ".join(filter(None, texts)), *([shot.picture] if fresh and shot.picture else ["No new picture: it looks as before."])],
                      ok=not why)

    pair = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
    return Tool("behind",
                "Work in a window that lies behind the owner's, while they go on with their own mouse, keyboard and front window. Only for when they are "
                "working themselves or ask for something in the background; otherwise computer. `window`: its id from the list of windows. Without "
                "actions it gives a picture of that window alone; places are in that picture. Not every program takes this: the answer says so. "
                "Only single keys, no combinations. type adds to the end of the field at coordinate; replace: in place of all it holds. target and "
                "risk as for computer.",
                _object(["window"], window={"type": "string"}, actions={"type": "array", "maxItems": MOST, "items": {
                    "type": "object", "required": ["action"], "properties": {
                        "action": {"type": "string", "enum": list(NEEDS)}, "coordinate": pair, "text": {"type": "string"},
                        "replace": {"type": "boolean"}, "scroll_direction": {"type": "string", "enum": list(TURNS)},
                        "scroll_amount": {"type": "number"}, "target": {"type": "string"}, "risk": {"type": "string", "enum": list(RISKS)}}}}), run)


__all__ = ["BEHIND", "Back"]
