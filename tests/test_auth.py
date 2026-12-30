"""Authentication as the framework owns it: the gate, the verbs, the token, and what the log keeps.

Driven through `App.handle` with a scripted channel, because the gate lives at the one door every
frame passes and a test that called `dests.dispatch` directly would be testing the half without it.

The properties asserted here are the ones the design argues for, in the order they matter:

- a gated landing point never reaches its handler from an anonymous connection, and the framework
  opens the login surface itself (the app cannot know the attempt happened);
- a login binds the connection, mints a token, and the SAME landing point then lands;
- the token survives a reconnect (that is why it exists) and a revocation does not;
- `auth=None` means no gate and no verbs — absent declaration, no door;
- the process log holds no password and no credential.
"""

from __future__ import annotations

import json
import time
import unittest
from typing import Any

from reflux.application import create_app, App
from reflux.auth import Auth, Cookie, Tokens
from reflux.hooks import HookRejected
from tests.fakes import run_sync
from reflux.protocol import AUTH_OPEN_SLOT, AUTH_SLOT, LOGIN, LOGOUT, SIGNUP, TOKEN_SLOT


def with_login(verify: Any) -> App:
    """An app whose `login` seam is `verify(ctx, credentials, mode) -> user id | None`.

    The old `Auth(verify=…)` shape, said in the current one: a seam returns a verdict tuple, so the
    adapter is where the two spellings meet and nothing else in this file has to change.
    """

    async def login(ctx: Any, credentials: dict, mode: str) -> tuple:
        user = verify(ctx, credentials, mode)
        return (True, user, {}) if user else (False, "登录失败")

    app = create_app()
    app.hooks.reflux.login(login)
    return app


class Scripted:
    """A connection with a script: yields its frames, then ends (so `handle` returns).

    The async channel `App.handle` reads (ADR 0002): `async for` in, `await send` out. Frames are
    written before `handle` returns, so a test reads `frames` without waiting for anything.
    """

    def __init__(self, *frames: dict, headers: dict[str, str] | None = None) -> None:
        self.script = [json.dumps(frame) for frame in frames]
        self.last_seen = time.monotonic()
        self.frames: list[list[dict]] = []
        # What the handshake carried, as `server._upgrade` hands it to the channel (ADR 0009).
        self.headers = dict(headers or {})

    def __aiter__(self) -> "Scripted":
        self._script = iter(self.script)
        return self

    async def __anext__(self) -> str:
        try:
            return next(self._script)
        except StopIteration:
            raise StopAsyncIteration from None

    async def send(self, text: str) -> None:
        self.frames.append(json.loads(text))

    async def ping(self, payload: bytes = b"") -> None:
        pass

    async def close(self, code: int = 1000) -> None:
        pass

    async def abort(self) -> None:
        pass


def ops_on(channel: Scripted, slot: str) -> list[dict]:
    """Every operation any frame addressed to `slot` — the login surface's home."""
    return [op for frame in channel.frames for op in frame if op.get("slot") == slot]


def ids(node) -> list[str]:
    """Every id in a node tree, so a marker can be found without pinning the whole shape."""
    found: list[str] = []
    if isinstance(node, dict):
        if "id" in node:
            found.append(str(node["id"]))
        for child in node.get("children") or []:
            found.extend(ids(child))
    elif isinstance(node, list):
        for item in node:
            found.extend(ids(item))
    return found


def verify(ctx, credentials, mode):
    """A deployment's verifier: one user, one password, and signup creates the same one."""
    if credentials.get("username") == "ada" and credentials.get("password") == "pw":
        return "user-ada"
    return None


class TestTheGate(unittest.TestCase):
    def test_an_anonymous_gated_event_never_reaches_its_handler(self) -> None:
        app = with_login(verify)
        called: list[dict] = []

        def handler(ctx, frame):
            called.append(frame)

        app.on("vault.other", handler, auth=True)
        channel = Scripted({"dest": "vault.other", "data": {"x": 1}})
        run_sync(app.handle(channel))

        self.assertEqual(called, [], "a gated event must not reach the app from a visitor")
        self.assertEqual(app.stats["refused"], 1)
        self.assertTrue(
            any("no user bound" in line for line in app.dests.log),
            f"the refusal is accounted for: {app.dests.log}",
        )
        # The framework opens the surface itself: the connection stays up and the app never learned.
        surface = ops_on(channel, AUTH_SLOT)
        self.assertTrue(surface, "the refusal must draw the login surface")
        self.assertIn("auth-form", ids(surface[-1]["data"]))
        opened = ops_on(channel, AUTH_OPEN_SLOT)
        self.assertTrue(opened, "the refusal must open the modal visibility slot")
        self.assertEqual(
            (((opened[-1].get("data") or {}).get("slot") or {}).get("value") or {}).get("default"),
            True,
            "the visibility node reads as a boolean true",
        )

    def test_the_same_event_lands_once_a_login_bound_the_connection(self) -> None:
        app = with_login(verify)
        seen: list[dict] = []
        app.on("vault.open", lambda ctx, frame: seen.append(ctx.data), auth=True)
        channel = Scripted(
            {"dest": LOGIN, "data": {"username": {"data": "ada", "payload": None},
                                     "password": {"data": "pw", "payload": None}}},
            {"dest": "vault.open", "data": {}},
        )
        run_sync(app.handle(channel))

        self.assertEqual(len(seen), 1, "after a login the gated event reaches its handler")
        self.assertEqual(seen[0]["user"], "user-ada")
        self.assertEqual(app.stats["refused"], 0)
        # The credential goes out as a marker on its own slot, and the surface slot is CLEARED:
        # the auth slot is the login surface's state (a modal frame bound to it closes when empty).
        markers = ops_on(channel, TOKEN_SLOT)
        self.assertTrue(any("reflux:token" in ids(op.get("data")) for op in markers))
        surface = ops_on(channel, AUTH_SLOT)
        self.assertTrue(surface, "login clears the surface slot")
        self.assertNotIn("data", surface[-1], "clearing is a `set` with no payload (ADR 0067)")
        opened = ops_on(channel, AUTH_OPEN_SLOT)
        self.assertTrue(opened, "login clears the modal visibility slot")
        self.assertNotIn("data", opened[-1], "clearing is a `set` with no payload (ADR 0067)")

    def test_a_wrong_password_draws_the_surface_and_binds_nothing(self) -> None:
        app = with_login(verify)
        app.on("vault.open", lambda ctx, frame: None, auth=True)
        channel = Scripted(
            {"dest": LOGIN, "data": {"username": "ada", "password": "nope"}},
            {"dest": "vault.open", "data": {}},
        )
        run_sync(app.handle(channel))

        self.assertEqual(app.stats["refused"], 1, "the gated event is still refused")
        surface = ops_on(channel, AUTH_SLOT)
        self.assertTrue(surface, "a refusal keeps the surface up")

    def test_without_a_declaration_there_is_no_gate(self) -> None:
        app = create_app()  # no auth= at all
        seen: list[dict] = []
        app.on("vault.open", lambda ctx, frame: seen.append(frame))
        channel = Scripted({"dest": "vault.open", "data": {}})
        run_sync(app.handle(channel))
        self.assertEqual(len(seen), 1, "no gate declared, no gate enforced")

    def test_without_auth_the_verbs_do_not_exist(self) -> None:
        app = create_app()
        self.assertNotIn(LOGIN, app.dests.names())
        self.assertNotIn(SIGNUP, app.dests.names())
        self.assertNotIn(LOGOUT, app.dests.names())
        channel = Scripted({"dest": LOGIN, "data": {}})
        run_sync(app.handle(channel))
        self.assertEqual(app.dests.refused, 1, "no door: the name is simply not registered")
        self.assertTrue(any("unregistered event" in line for line in app.dests.log))


class TestTheToken(unittest.TestCase):
    def test_a_token_carries_the_same_user_onto_a_new_connection(self) -> None:
        app = with_login(verify)
        who: list = []

        def on_connect(ctx, frame):
            who.append(ctx.data.get("user"))

        app.on("connect", on_connect)
        first = Scripted({"dest": LOGIN, "data": {"username": "ada", "password": "pw"}})
        run_sync(app.handle(first))
        self.assertEqual(len(app.tokens), 1)
        token = next(iter(app.tokens._rows))

        second = Scripted({"dest": "reflux:hello", "data": {"path": "/", "token": token}})
        run_sync(app.handle(second))
        self.assertEqual(who, ["user-ada"], "hello adopts the token before anything is drawn")

    def test_a_revoked_token_leaves_the_next_connection_anonymous(self) -> None:
        app = with_login(verify)
        who: list = []
        app.on("connect", lambda ctx, frame: who.append(ctx.data.get("user")))

        first = Scripted(
            {"dest": LOGIN, "data": {"username": "ada", "password": "pw"}},
            {"dest": LOGOUT, "data": {}},
        )
        run_sync(app.handle(first))
        self.assertEqual(len(app.tokens), 0, "logout drops the row")

        stale = "0" * 22
        second = Scripted({"dest": "reflux:hello", "data": {"path": "/", "token": stale}})
        run_sync(app.handle(second))
        self.assertEqual(who, [None], "an unknown token is simply a visitor")

    def test_a_logout_answers_with_the_surface_it_put_back(self) -> None:
        """An app whose login seam is a hook has no `Auth` object — the logout may not reach for one.

        It did (`self.auth.screen`), and the AttributeError was swallowed by the dispatcher's log: the
        token was dropped, nothing was sent, and the browser kept both the token and the page it had.
        """
        app = with_login(verify)
        channel = Scripted(
            {"dest": LOGIN, "data": {"username": "ada", "password": "pw"}},
            {"dest": LOGOUT, "data": {}},
        )
        run_sync(app.handle(channel))
        self.assertEqual(len(app.tokens), 0, "the row is gone")
        surfaces = ops_on(channel, AUTH_SLOT)
        self.assertEqual(len(surfaces), 2, "one clear on login, one surface put back on logout")
        self.assertIn("auth-form", ids(surfaces[-1].get("data")))
        self.assertNotIn("reflux:token", ids(surfaces[-1].get("data")))
        markers = ops_on(channel, TOKEN_SLOT)
        self.assertTrue(markers, "the empty marker reaches the credential slot")
        self.assertIn("reflux:token", ids(markers[-1].get("data")))
        self.assertEqual(
            markers[-1]["data"]["children"][0]["slot"]["value"]["default"],
            "",
            "logout says the credential is gone with an EMPTY marker",
        )
        self.assertFalse([line for line in app.dests.log if "raised" in line], app.dests.log)

    def test_the_idle_window_expires_a_token_on_its_lookup(self) -> None:
        table = Tokens(idle_window=0.01)
        token = table.mint("u1")
        self.assertEqual(table.touch(token), "u1")
        time.sleep(0.02)
        self.assertIsNone(table.touch(token), "a token gone quiet past the window is not a user")
        self.assertEqual(len(table), 0, "and looking it up is what drops it")

    def test_a_login_on_the_same_connection_rotates_its_token(self) -> None:
        app = with_login(verify)
        channel = Scripted(
            {"dest": LOGIN, "data": {"username": "ada", "password": "pw"}},
            {"dest": LOGIN, "data": {"username": "ada", "password": "pw"}},
        )
        run_sync(app.handle(channel))
        self.assertEqual(len(app.tokens), 1, "the second login replaced the first token")


class TestTheLog(unittest.TestCase):
    def test_the_log_keeps_no_password_and_no_token(self) -> None:
        app = with_login(lambda ctx, creds, mode: "user-ada")
        channel = Scripted(
            {"dest": SIGNUP, "data": {"username": "ada", "password": "hunter2"}},
        )
        run_sync(app.handle(channel))
        lines = json.dumps(app.log)
        self.assertNotIn("hunter2", lines)
        token = next(iter(app.tokens._rows))
        second = Scripted({"dest": "reflux:hello", "data": {"path": "/", "token": token}})
        run_sync(app.handle(second))
        # What comes IN never carries the secret. What goes OUT does carry the token once — that is
        # the delivery itself (the marker the runtime keeps), so the rule is about the inbound half.
        inbound = [entry for direction, entry in app.log if direction == "recv"]
        self.assertNotIn(token, json.dumps(inbound), "hello's token must be redacted")
        self.assertIn("reflux:token", json.dumps([e for d, e in app.log if d == "send"]))

    def test_a_page_form_and_a_program_frame_reach_verify_the_same(self) -> None:
        from reflux.auth import credentials_of

        page = {"data": {"username": {"data": "ada", "payload": None}}}
        program = {"data": {"username": "ada"}}
        self.assertEqual(credentials_of(page), {"username": "ada"})
        self.assertEqual(credentials_of(program), {"username": "ada"})


class TestTheChain(unittest.TestCase):
    """Who this connection is: asked of a chain of methods, first answer wins (ADR 0009)."""

    def _hello(self, app: App, **kwargs: Any) -> "Scripted":
        channel = Scripted({"dest": "reflux:hello", "data": {"path": "/"}}, **kwargs)
        run_sync(app.handle(channel))
        return channel

    def test_a_cookie_set_by_the_embedding_site_names_the_user(self) -> None:
        app = create_app()

        async def verify(ctx: Any, value: str) -> str | None:
            return "user-ada" if value == "sso-123" else None

        app.hooks.reflux.auth(Cookie("sid", verify))
        seen: list = []
        app.on("connect", lambda ctx, frame: seen.append(ctx.user))
        self._hello(app, headers={"cookie": "theme=dark; sid=sso-123"})
        self.assertEqual(seen, ["user-ada"])

    def test_a_later_method_overrides_an_earlier_one(self) -> None:
        app = create_app()
        asked: list[str] = []
        who: list = []
        app.on("connect", lambda ctx, frame: who.append(ctx.user))

        async def cookie(ctx: Any) -> str | None:
            asked.append("cookie")
            return "user-from-cookie"

        async def login(ctx: Any) -> str | None:
            asked.append("login")
            return "user-from-login"

        async def quiet(ctx: Any) -> str | None:
            asked.append("quiet")
            return None

        app.hooks.reflux.auth(cookie, priority=10)
        app.hooks.reflux.auth(login, priority=20)
        app.hooks.reflux.auth(quiet, priority=30)
        self._hello(app)
        self.assertEqual(asked, ["cookie", "login", "quiet"], "every method is asked")
        self.assertEqual(who, ["user-from-login"], "the later claim wins; a silent one changes nothing")

    def test_a_refused_cookie_still_draws_the_page_and_says_why(self) -> None:
        app = create_app()

        async def refuse(ctx: Any) -> str | None:
            raise HookRejected(401, "会话已过期")

        app.hooks.reflux.auth(refuse)
        reasons: list = []
        app.on("connect", lambda ctx, frame: reasons.append(ctx.data.get("auth_refused")))
        self._hello(app, headers={"cookie": "sid=stale"})
        self.assertEqual(reasons, ["会话已过期"], "the page still runs; the reason is kept")

    def test_the_framework_token_is_one_method_and_may_be_put_last(self) -> None:
        app = with_login(verify)
        run_sync(
            app.handle(
                Scripted({"dest": LOGIN, "data": {"username": "ada", "password": "pw"}})
            )
        )
        token = next(iter(app.tokens._rows))

        async def nothing(ctx: Any) -> str | None:
            return None

        app.hooks.reflux.auth(nothing, priority=50)  # before the token's 100
        seen: list = []
        app.on("connect", lambda ctx, frame: seen.append(ctx.user))
        self._hello(app, headers={"cookie": ""})
        self.assertEqual(seen, [None])
        run_sync(app.handle(Scripted({"dest": "reflux:hello", "data": {"path": "/", "token": token}})))
        self.assertEqual(seen, [None, "user-ada"], "the token method is in the chain, not beside it")

    def test_an_expired_cookie_does_not_stop_a_valid_login(self) -> None:
        app = create_app()

        async def stale(ctx: Any) -> str | None:
            raise HookRejected(401, "会话已过期")

        async def login(ctx: Any) -> str | None:
            return "user-ada"

        app.hooks.reflux.auth(stale, priority=10)
        app.hooks.reflux.auth(login, priority=20)
        who: list = []
        app.on("connect", lambda ctx, frame: who.append((ctx.user, ctx.data.get("auth_refused"))))
        self._hello(app, headers={"cookie": "sid=old"})
        self.assertEqual(who, [("user-ada", None)], "a refusal is one method's, not the chain's")

    def test_cookies_are_parsed_without_decoding_them(self) -> None:
        app = create_app()
        kept: list = []
        app.on("connect", lambda ctx, frame: kept.append(ctx.device))
        channel = self._hello(app, headers={"cookie": "a=1; b=x=y; a=2; ; c"})
        self.assertEqual(kept[0].cookies(), {"a": "1", "b": "x=y", "c": ""})
        self.assertEqual(channel.headers["cookie"], "a=1; b=x=y; a=2; ; c")


if __name__ == "__main__":
    unittest.main()

class TheLoginSurface(unittest.TestCase):
    """A field has no exit of its own (ADR 0032 §2, revised): its exit is the loom's.

    The password field still has to say what it is — a `password` input, not a text one — and that
    is the field's own `kind` (ADR 0032 §2, revised 2026-11-24): a field has one type, and it is
    neither the read's nor the write's.
    """

    def test_the_password_field_carries_its_kind_and_no_sink(self) -> None:
        from reflux.sdk import dump, h

        node = h.input(tag="pass", kind="password", id="auth-pass")
        wire = dump(node)
        self.assertNotIn("sink", wire, "a field has no exit of its own")
        self.assertEqual((wire.get("attrs") or {}).get("kind"), "password")
        self.assertEqual(wire["tag"], "pass", "and its membership, which is what makes it send")
