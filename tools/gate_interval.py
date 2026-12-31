#!/usr/bin/env python3
"""Interval gate — the notched picker (`kind: {type: number, unit}`) behaves as a scale.

An interval with a `unit` is drawn as its notches instead of as a slider: one sign per step, the
number inside it, the card fused onto the chip. What a scale owes a reader is that the marks do not
move — icon 2 says 2 whatever the value is — so this gate watches the things that make that true and
the things that break it:

- the card's head lands on the chip at **0 px** (the chip is the readout, and it does not jump when
  the card opens);
- the ladder holds every candidate, each with the number it was born with, and nothing is reordered
  or filtered by the current value;
- the current value is the only marked candidate, and clicking it again is the way back to no choice;
- an interval that crosses zero has **no notch for zero** (zero is the absence of a choice) and its
  minus side sits against the plus side;
- the choice reaches the page's frame when the loom is pressed.

    python3 tools/gate_interval.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the cdp fixture
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the reflux package

from cdp import Cdp, console_errors, open_page, report

from reflux import Slot, wire
from reflux.application import App
from reflux.sdk import h
from reflux.sdk._parse import dump

PAGE = "/"

# A filled star: the number is the card showing through the sign, so the sign has to be solid.
STAR = (
    '<svg viewBox="0 0 24 24"><path fill="currentColor" '
    'd="M12 2l3 7h7l-5.6 4.3 2.1 6.7L12 16.6 5.5 20l2.1-6.7L2 9h7z"/></svg>'
)

# What the control is told to paint itself: the chip that holds a value and the rungs it lights are
# one colour, and a control nobody has touched stays muted.
TINT = "#cc241d"

# The renderer puts no id on a picker's root, so the two widgets are addressed by order.
UNSIGNED = "document.querySelectorAll('.picker.interval')[0]"
SIGNED = "document.querySelectorAll('.picker.interval')[1]"
QUICK = "document.querySelectorAll('.picker.interval')[2]"

PROBE = """(() => {
  const w = %s;
  const chip = w.querySelector('.picker-chip .notch');
  const card = w.querySelector('.picker-card');
  const head = card && card.querySelector('.notch.head');
  const picks = card ? [...card.querySelectorAll('.notch.pick')] : [];
  const at = e => e ? [Math.round(e.getBoundingClientRect().left * 10) / 10,
                       Math.round(e.getBoundingClientRect().top * 10) / 10] : null;
  // The minus is drawn beside the sign, not inside the number: it has no room there. Both the
  // digit and the minus are always in the box (a box that is rebuilt while the hand moves can
  // swallow a click), so "carries a number" is a question about visibility, not presence.
  const shown = e => !!e && getComputedStyle(e).display !== 'none';
  const digit = e => {
    if (!e) return null;
    const b = e.querySelector('b');
    if (!shown(b)) return null;
    return (shown(e.querySelector('.sign')) ? '-' : '') + b.textContent;
  };
  return JSON.stringify({
    open: !!card,
    chip: at(chip),
    head: at(head),
    chipDigit: digit(chip),
    // The rungs carry no number: how much is how many are lit.
    count: picks.length,
    written: picks.filter(p => p.querySelector('b')).length,
    lit: picks.filter(p => p.classList.contains('lit')).length,
    signs: picks.filter(p => p.querySelector('.sign')).length
  });
})()"""


def tree() -> Any:
    """One unsigned interval in a loom (so its choice has an uplink) and one signed interval."""
    return h.frame(
        h.loom(
            h.picker(
                tag="imp",
                kind={"type": "number", "min": 1, "max": 5, "unit": STAR, "tint": TINT},
            ),
            h.button("send", id="gate-interval-send"),
            submit=["button"],
            dest={'value': Slot("gate.interval")},
        ),
        h.picker(
            tag="signed",
            kind={"type": "number", "min": -2, "max": 2, "unit": STAR},
        ),
        # `quick`: the head is the toggle — one click puts the value away, the next brings it back
        h.picker(
            tag="quick",
            kind={"type": "number", "min": 1, "max": 5, "unit": STAR, "quick": True},
        ),
    )


def centre(cdp: Cdp, expr: str) -> tuple[float, float]:
    box = json.loads(
        cdp.eval(
            f"(() => {{ const r = ({expr}).getBoundingClientRect();"
            " return JSON.stringify([r.left + r.width / 2, r.top + r.height / 2]); })()"
        )
    )
    return box[0], box[1]


def hover(cdp: Cdp, expr: str) -> None:
    x, y = centre(cdp, expr)
    cdp.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
    time.sleep(0.7)


def leave(cdp: Cdp) -> None:
    """Park the pointer away from every control: a second hover has to be a real entry, and a
    pointer that never left the chip fires no enter — the card would stay shut.

    The bottom-right corner, not (2, 2): an open interval card hangs under its chip at the top-left
    and covers the origin, so parking there never leaves the picker (its `mouseleave` never fires)
    and the open card then sits over the next chip.
    """
    cdp.call(
        "Input.dispatchMouseEvent",
        type="mouseMoved",
        x=float(cdp.eval("innerWidth - 2") or 2),
        y=float(cdp.eval("innerHeight - 2") or 2),
        button="none",
    )
    time.sleep(0.5)


def press(cdp: Cdp, expr: str) -> None:
    """A real press at the element's centre — the same pointer path a person takes."""
    x, y = centre(cdp, expr)
    cdp.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
    time.sleep(0.4)
    cdp.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
    cdp.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
    time.sleep(0.9)


def read(cdp: Cdp, widget: str) -> dict:
    return json.loads(cdp.eval(PROBE % widget))


def main() -> int:
    app = App()
    frames: list[dict] = []
    app.on("gate.interval", lambda ctx, frame: frames.append(frame))
    checks: list[tuple[str, bool, str]] = []

    with open_page(path=PAGE, app=app, settle=0.8) as (cdp, _base):
        device = next(iter(app.live()), None)
        if device is None:
            print("no device: the page never connected")
            return 1
        device.send(wire.draw(wire.create(dump(tree()))))
        time.sleep(1.2)
        cdp.drain()

        # 1 — nothing chosen yet: a bare chip, and the whole ladder standing straight
        hover(cdp, UNSIGNED + ".querySelector('.picker-chip')")
        seen = read(cdp, UNSIGNED)
        checks.append(("the card opens on hover", seen["open"], f"open={seen['open']}"))
        checks.append(
            (
                "the head does not move: 0 px from the chip",
                seen["chip"] == seen["head"],
                f"chip={seen['chip']} head={seen['head']}",
            )
        )
        checks.append(
            (
                "nothing chosen: the chip carries no number",
                seen["chipDigit"] is None,
                f"chip={seen['chipDigit']}",
            )
        )
        checks.append(
            (
                "five candidates stand, and not one of them is written on",
                seen["count"] == 5 and seen["written"] == 0,
                f"count={seen['count']} written={seen['written']}",
            )
        )
        checks.append(("nothing is lit yet", seen["lit"] == 0, f"lit={seen['lit']}"))

        # 2 — the third candidate is 3, and choosing it changes the chip, not the ladder
        press(cdp, UNSIGNED + ".querySelectorAll('.picker-card .notch.pick')[2]")
        hover(cdp, UNSIGNED + ".querySelector('.picker-chip')")
        after = read(cdp, UNSIGNED)
        checks.append(("the chip reads the choice", after["chipDigit"] == "3", f"chip={after['chipDigit']}"))
        checks.append(
            ("the choice lights that many rungs", after["lit"] == 3, f"lit={after['lit']}")
        )

        # 2a — one colour: the chip holding the value and the rung it lights are the same tint
        seen_colour = json.loads(
            cdp.eval(
                f"(() => {{ const w = {UNSIGNED};"
                " const rungs = [...w.querySelectorAll('.picker-card .notch.pick')];"
                " const at = e => e ? getComputedStyle(e).color : null;"
                " return JSON.stringify({chip: at(w.querySelector('.picker-chip')),"
                "  lit: at(rungs.filter(r => r.classList.contains('lit'))[0]),"
                "  unlit: at(rungs.filter(r => !r.classList.contains('lit'))[0])}); })()"
            )
        )
        checks.append(
            (
                "the chip and the rungs it lights are one colour, the one the page declared",
                seen_colour["chip"] == seen_colour["lit"] == "rgb(204, 36, 29)"
                and seen_colour["unlit"] != seen_colour["lit"],
                f"chip={seen_colour['chip']} lit={seen_colour['lit']} unlit={seen_colour['unlit']}",
            )
        )

        # 2b — the pointer lights the run from the chip out to itself, without choosing anything
        x, y = centre(cdp, UNSIGNED + ".querySelectorAll('.picker-card .notch.pick')[4]")
        cdp.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
        time.sleep(0.4)
        run = read(cdp, UNSIGNED)
        checks.append(("the pointer lights the run it is on", run["lit"] == 5, f"lit={run['lit']}"))

        # 2c — the chip is the placeholder the ladder replaces: while the pointer is on a
        # candidate it reads THAT number, so "how much" (the lit run) and "which" (the digit)
        # can never disagree. The pointer is on the top rung from 2b, and 3 was chosen in 2.
        on_top = read(cdp, UNSIGNED)
        checks.append(
            (
                "the chip reads the candidate under the pointer, not the stored value",
                on_top["chipDigit"] == "5",
                f"chip={on_top['chipDigit']} (stored 3)",
            )
        )
        x, y = centre(cdp, UNSIGNED + ".querySelectorAll('.picker-card .notch.pick')[0]")
        cdp.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
        time.sleep(0.4)
        on_bottom = read(cdp, UNSIGNED)
        checks.append(
            (
                "the number follows the pointer down the ladder",
                on_bottom["chipDigit"] == "1" and on_bottom["lit"] == 1,
                f"chip={on_bottom['chipDigit']} lit={on_bottom['lit']}",
            )
        )
        # Back on the chip is off the ladder: nothing was chosen, so the stored value returns.
        x, y = centre(cdp, UNSIGNED + ".querySelector('.picker-chip')")
        cdp.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
        time.sleep(0.4)
        restored = read(cdp, UNSIGNED)
        checks.append(
            (
                "off the ladder, the stored value is back",
                restored["chipDigit"] == "3" and restored["lit"] == 3,
                f"chip={restored['chipDigit']} lit={restored['lit']}",
            )
        )
        # Park the pointer: the next section enters a different control, and an enter that
        # starts where the pointer already stands never fires.
        leave(cdp)

        # 3 — the same number again is the way back to nothing. The pointer is moved off the
        # ladder first: while it stands on a notch the chip says THAT number (2c), so "nothing is
        # stored" is a question asked from off the ladder.
        hover(cdp, UNSIGNED + ".querySelector('.picker-chip')")
        press(cdp, UNSIGNED + ".querySelectorAll('.picker-card .notch.pick')[2]")
        leave(cdp)
        hover(cdp, UNSIGNED + ".querySelector('.picker-chip')")
        cleared = read(cdp, UNSIGNED)
        checks.append(
            ("the same number again clears", cleared["chipDigit"] is None, f"chip={cleared['chipDigit']}")
        )
        # Closed again before the next widget is entered: an open card lies over the two chips
        # below it, so "hover the quick chip" would have hovered this card instead.
        leave(cdp)

        # 3a — quick: the head puts the value away and brings it back, and the value it brings
        # back is the one it just dropped (a filter out of the way in one click, back where it was)
        hover(cdp, QUICK + ".querySelector('.picker-chip')")
        press(cdp, QUICK + ".querySelectorAll('.picker-card .notch.pick')[2]")
        leave(cdp)
        hover(cdp, QUICK + ".querySelector('.picker-chip')")
        held = read(cdp, QUICK)
        press(cdp, QUICK + ".querySelector('.picker-card .notch.head')")
        put_away = read(cdp, QUICK)
        leave(cdp)
        hover(cdp, QUICK + ".querySelector('.picker-chip')")
        press(cdp, QUICK + ".querySelector('.picker-card .notch.head')")
        brought_back = read(cdp, QUICK)
        checks.append(
            (
                "quick: the head puts the value away",
                held["chipDigit"] == "3" and put_away["chipDigit"] is None,
                f"held={held['chipDigit']} away={put_away['chipDigit']}",
            )
        )
        checks.append(
            (
                "quick: the same head brings back the value it put away",
                brought_back["chipDigit"] == "3",
                f"back={brought_back['chipDigit']}",
            )
        )

        # 4 — signed: zero is not a notch, and the minus side sits against the plus side
        hover(cdp, SIGNED + ".querySelector('.picker-chip')")
        signed = read(cdp, SIGNED)
        checks.append(
            (
                "signed: no notch for zero, and only the minus side is signed",
                signed["count"] == 4 and signed["signs"] == 2,
                f"count={signed['count']} signs={signed['signs']}",
            )
        )

        # 5 — the choice is a value the page hears: the loom's press packs the field
        hover(cdp, UNSIGNED + ".querySelector('.picker-chip')")
        press(cdp, UNSIGNED + ".querySelectorAll('.picker-card .notch.pick')[4]")
        press(cdp, "document.querySelector('.button')")
        time.sleep(0.5)
        packed = [f for f in frames if (f.get("data") or {}).get("imp") is not None]
        checks.append(
            (
                "the choice reaches the frame",
                bool(packed) and packed[-1]["data"]["imp"] == 5,
                f"frames={frames}",
            )
        )

        errs = console_errors(cdp)
        checks.append(("no console errors", not errs, "; ".join(errs)[:140] or "none"))

    return report(checks, gate="INTERVAL GATE")


if __name__ == "__main__":
    sys.exit(main())