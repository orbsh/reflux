#!/usr/bin/env python3
"""T9 gate — the reference app in a real browser: is the SDK enough to write an application?

`examples/zh/demo_app.py` is the only application in this repo written the way an application is written
(SDK builders + `wire` + the route table), and until this gate nothing drove it: it was `gate_t7`'s
device fixture and nothing more. So the question T9 asks is not about a mechanism — every mechanism
has its own gate — but about the whole: the four advertised interactions, two declared routes, the
framework's built-in 404, and authentication end to end (a gated landing point, the venue's login
verb, a token that survives a RELOAD, and a logout that revokes).

Navigation is asserted as the **mirror**, not as an anchor: accrete has no URL-bearing type, so the
demo moves between pages with a one-button loom, and the producer answers with a new structure
that carries a new `reflux:path` marker; the address bar follows because the runtime mirrors that
marker (`gate_t6` pins the runtime, this gate uses it).

The 404 check is new ground: it could not exist before M1.7, when the built-in 404 was still the
retired shell's shape and drew nothing on this page. It is an accrete node now (two token variants),
so a deep link to an unregistered path must land on it and the bar must stay where the client is.

    python3 tools/gate_t9.py

Exit code 0 = gate passed.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the cdp fixture
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the reflux package

from cdp import Cdp, console_errors, open_page, report

from examples.zh import demo_app as demo

PAGE = "/"


def wait_for(predicate, timeout: float = 5.0):
    """Poll until the predicate is truthy — the DOM lands asynchronously, the bar after it."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        got = predicate()
        if got:
            return got
        time.sleep(0.03)
    return predicate()


def body(cdp: Cdp) -> str:
    return cdp.eval("document.body.innerText") or ""


def credential(cdp: Cdp) -> str:
    """The token the client is holding, read off the marker the framework hides in the page.

    A login's evidence is the credential, not a sentence: the surface is a surface, so a word left
    in it would stay on the page for the rest of the connection (and the words belong to the app —
    the demo says who is bound in its own header).
    """
    return (cdp.eval("document.getElementById('reflux:token')?.textContent || ''") or "").strip()


def seen(cdp: Cdp, text: str) -> bool:
    return text in body(cdp)


def rows(cdp: Cdp) -> int:
    """The buttons inside the list slot — one per row (each row is a one-button loom)."""
    return cdp.eval("document.querySelectorAll('#rows .button').length") or 0


def row_texts(cdp: Cdp) -> list[str]:
    """The list's rows in screen order — each cargo frame carries its row's text."""
    return cdp.eval(
        "[...document.querySelectorAll('#rows [id$=\"-cargo\"]')].map(el => (el.innerText || '').trim())"
    ) or []


def frames(app, event: str) -> list[dict]:
    return [
        frame
        for direction, frame in list(app.log)
        if direction == "recv" and isinstance(frame, dict) and frame.get("dest") == event
    ]


def press_enter(cdp: Cdp) -> None:
    """A real Enter keydown/keyup on whatever is focused (the renderer listens on keydown)."""
    for kind in ("keyDown", "keyUp"):
        cdp.call(
            "Input.dispatchKeyEvent",
            type=kind,
            key="Enter",
            code="Enter",
            windowsVirtualKeyCode=13,
            nativeVirtualKeyCode=13,
            text="\r" if kind == "keyDown" else "",
        )


def type_into(cdp: Cdp, index: int, text: str, *, enter: bool = True) -> None:
    """Type into the index-th input of the page (the tree's order is the demo app's own)."""
    cdp.eval(f"document.querySelectorAll('input')[{index}].focus()")
    cdp.type_text(text)
    if enter:
        press_enter(cdp)


# A drag is the browser's gesture: `dragstart` on the source frame writes the cargo into the
# renderer's page-level session, and the drop on the landing frame is what emits (ADR 0034). The row's
# cargo is a draggable `frame` named `<row id>-cargo`; the landing frame names itself `archive`.
# Synthetic events carry a real DataTransfer — `dragstart` writes a label into it, and Firefox refuses
# a drag without.
DRAG_FIRST_ROW = """(() => {
  const grab = document.querySelector('.tiles [id$="-cargo"]');
  const dock = document.getElementById('archive');
  if (!grab || !dock) return 'missing';
  const dt = new DataTransfer();
  const fire = (el, type) => el.dispatchEvent(new DragEvent(type, {bubbles: true, cancelable: true, dataTransfer: dt}));
  fire(grab, 'dragstart');
  fire(dock, 'dragenter');
  fire(dock, 'dragover');
  fire(dock, 'drop');
  fire(grab, 'dragend');
  return 'ok';
})()"""


DRAG_LAST_ROW_ONTO_FIRST = """(() => {
  const rows = [...document.querySelectorAll('#rows [id$="-cargo"]')];
  const grab = rows[rows.length - 1], onto = rows[0];
  if (!grab || !onto || grab === onto) return 'missing';
  const dt = new DataTransfer();
  const fire = (el, type) => el.dispatchEvent(new DragEvent(type, {bubbles: true, cancelable: true, dataTransfer: dt}));
  fire(grab, 'dragstart');
  fire(onto, 'dragenter');
  fire(onto, 'dragover');
  fire(onto, 'drop');
  fire(grab, 'dragend');
  return grab.id + '>' + onto.id;
})()"""


def click_label(cdp: Cdp, label: str, *, nth: int = 0) -> None:
    """Click the button that says `label` (a button's label is its own value) — no index guessing."""
    cdp.click_js(
        f"[...document.querySelectorAll('.button')]"
        f".filter(el => (el.innerText || '').trim() === {json.dumps(label)})[{nth}]"
    )


def main() -> int:
    app = demo.app
    checks: list[tuple[str, bool, str]] = []
    base_url = ""

    with open_page(path=PAGE, app=app, settle=0.5) as (cdp, base):
        base_url = base
        drawn = wait_for(lambda: seen(cdp, "演示") and rows(cdp) == 2)
        checks.append(
            (
                "the reference app draws its page and seeds the list",
                bool(drawn),
                f"heading={'演示' in body(cdp)} rows={rows(cdp)}",
            )
        )
        if not drawn:
            return report(checks, gate="T9 GATE")

        # 1 — an input's Enter uplinks, and the text that reads the slot follows.
        type_into(cdp, 0, "hello")
        echoed = wait_for(lambda: seen(cdp, "hello"))
        checks.append(("an input's Enter reaches the slot it wrote", bool(echoed), f"echo={'hello' in body(cdp)}"))

        # 2 — one loom submit adds a row (the add loom's button is the page's own).
        click_label(cdp, "加一行")
        added = wait_for(lambda: rows(cdp) == 3)
        checks.append(("a one-button loom adds a row", bool(added), f"rows={rows(cdp)}"))

        # 3 — a row's own loom removes that row, by the identity it carried up.
        click_label(cdp, "删", nth=0)
        removed = wait_for(lambda: rows(cdp) == 2 and "第一行" not in body(cdp))
        checks.append(
            (
                "a row's loom removes it by identity",
                bool(removed),
                f"rows={rows(cdp)} first_row={'第一行' in body(cdp)}",
            )
        )

        # 4 — the other way out of a row: drag it onto the archive frame. The gesture itself reports
        #     nothing; the landing frame uplinks `{id, tag}` and the handler resolves the row's id.
        before = len(frames(app, "row.archive"))
        cdp.eval(DRAG_FIRST_ROW)
        archived = wait_for(lambda: seen(cdp, "已归档") and rows(cdp) == 1)
        checks.append(
            (
                "a row dragged onto the archive frame is archived by the landing frame's uplink",
                bool(archived) and len(frames(app, "row.archive")) == before + 1,
                (f"rows={rows(cdp)} frames+{len(frames(app, 'row.archive')) - before} "
                f"line={'已归档' in body(cdp)}"),
            )
        )

        # 4b — the same gesture, a different landing: a row dropped on another row reorders the list,
        #      and the wire says one `move` (the keyed step reuses that row's node; nothing is rebuilt).
        click_label(cdp, "加一行")
        click_label(cdp, "加一行")
        wait_for(lambda: rows(cdp) == 3)
        order, before_moves = row_texts(cdp), len(frames(app, "row.move"))
        cdp.eval(DRAG_LAST_ROW_ONTO_FIRST)
        reordered = wait_for(lambda: row_texts(cdp) == [order[-1]] + order[:-1])
        checks.append(
            (
                "a row dropped on another row reorders the list with one move",
                bool(reordered) and len(frames(app, "row.move")) == before_moves + 1,
                f"order={row_texts(cdp)} moves+{len(frames(app, 'row.move')) - before_moves}",
            )
        )

        # 5 — a gated landing point, clicked by a visitor: the framework opens the login surface
        #     instead of reaching the handler. The app never learns the attempt happened.
        click_label(cdp, "私密")
        refused = wait_for(lambda: seen(cdp, "演示登录") and "机密内容" not in body(cdp))
        checks.append(
            (
                "a gated event from a visitor opens the login surface",
                bool(refused),
                f"surface={'演示登录' in body(cdp)} secret={'机密内容' in body(cdp)}",
            )
        )

        # 6 — the login loom is the framework's VERB: every field arrives packed and the answer is a
        #     token, drawn into the `auth` region as the marker the client keeps.
        type_into(cdp, 1, "ada")
        type_into(cdp, 2, "pw")
        click_label(cdp, "登录")
        signed_in = wait_for(lambda: bool(credential(cdp)))
        checks.append(
            (
                "the login loom reaches the venue's verb and binds the connection",
                bool(signed_in),
                f"credential={'yes' if credential(cdp) else 'no'}",
            )
        )

        # 7 — the same click now lands: the gate asked a declaration, and the declaration is satisfied.
        click_label(cdp, "私密")
        secret = wait_for(lambda: "机密内容" in body(cdp))
        checks.append(
            ("the same event lands once a user is bound", bool(secret), f"secret={'机密内容' in body(cdp)}")
        )

        # 8 — a refresh is a NEW connection, and it is still the same person: that is the whole
        #     reason the token exists. The browser keeps it; hello hands it back.
        before_reload = len(frames(app, "reflux:hello"))
        cdp.call("Page.navigate", url=base_url + "/")
        reloaded = wait_for(
            lambda: len(frames(app, "reflux:hello")) > before_reload and seen(cdp, "演示")
        )
        click_label(cdp, "私密")
        again = wait_for(lambda: "机密内容" in body(cdp))
        checks.append(
            (
                "a reload is the same user (the token survives the socket)",
                bool(reloaded) and bool(again),
                f"reloaded={bool(reloaded)} secret_after_reload={'机密内容' in body(cdp)}",
            )
        )

        # 9 — revoking is one row going away, and the browser hears it as an EMPTY marker.
        click_label(cdp, "退出")
        wait_for(lambda: not credential(cdp))
        click_label(cdp, "私密")
        revoked = wait_for(lambda: seen(cdp, "演示登录") and "机密内容" not in body(cdp))
        checks.append(
            (
                "a logout revokes: the next gated click asks again",
                bool(revoked),
                f"surface={'演示登录' in body(cdp)} secret={'机密内容' in body(cdp)}",
            )
        )

        # 10 — navigation is a submit, and the address bar follows the marker (the mirror).
        before_nav = len(frames(app, "reflux:nav"))
        click_label(cdp, "关于")
        moved = wait_for(lambda: seen(cdp, "关于") and cdp.eval("location.pathname") == "/about")
        checks.append(
            (
                "a submit moves the page and the marker moves the address bar",
                bool(moved),
                f"location={cdp.eval('location.pathname')} about={'关于' in body(cdp)}",
            )
        )

        # 11 — and back the other way, the same mechanism.
        click_label(cdp, "回到演示")
        back_home = wait_for(lambda: seen(cdp, "演示") and cdp.eval("location.pathname") == "/")
        checks.append(
            (
                "the other direction is the same mechanism",
                bool(back_home),
                f"location={cdp.eval('location.pathname')}",
            )
        )

        # 12 — the browser's own back is one `reflux:nav`, and the producer answers it.
        len(frames(app, "reflux:nav"))
        cdp.eval("history.back()")
        navs = wait_for(lambda: frames(app, "reflux:nav")[before_nav:] or None)
        nav = (navs or [{}])[0]
        landed = wait_for(
            lambda: seen(cdp, "关于") and cdp.eval("location.pathname") == "/about"
        )
        checks.append(
            (
                "back is one reflux:nav carrying the app path",
                len(navs or []) == 1 and nav.get("data") == {"path": "/about"} and bool(landed),
                f"frames={len(navs or [])} data={nav.get('data')!r} location={cdp.eval('location.pathname')}",
            )
        )

        # 13 — nothing matched is the framework's own page, and the bar stays where the client is.
        cdp.call("Page.navigate", url=base_url + "/nope")
        not_found = wait_for(lambda: seen(cdp, "404") and seen(cdp, "/nope"))
        checks.append(
            (
                "an unregistered path draws the built-in 404",
                bool(not_found) and cdp.eval("location.pathname") == "/nope",
                f"location={cdp.eval('location.pathname')} text={body(cdp)[:40]!r}",
            )
        )

        # 16 — the transport clock, held open past one server heartbeat. Nothing is sent by the page: the
        #      server pings at 10 s and the browser answers from its network stack, so an idle page keeps the
        #      device it opened. The failure this catches is a page that reconnects on a timer of its own, or a
        #      server that pings without ever hearing back.
        before_devices = app.stats["issued"]
        time.sleep(12.0)
        steady = len(app.live()) >= 1 and app.stats["issued"] == before_devices
        checks.append(
            (
                "an idle page past the server's heartbeat keeps its connection",
                bool(steady),
                f"issued+{app.stats['issued'] - before_devices} live={len(app.live())}",
            )
        )

        errors = console_errors(cdp)
        checks.append(("zero console errors", not errors, "none" if not errors else str(errors)))

    return report(checks, gate="T9 GATE")


if __name__ == "__main__":
    sys.exit(main())