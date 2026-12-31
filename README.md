# reflux

**English** | [中文](README.zh-CN.md)

A UI stack where the producer sends **operations**, not HTML.

The browser runs a WebAssembly renderer that knows one vocabulary (accrete: the node and
action set the renderer itself implements) and nothing about your application. Your process builds
nodes from that vocabulary and sends small frames: *create this structure*, *set this slot*, *append
this row*. The page draws it, and sends back what the user did.

Nothing is templated, nothing is compiled per app, and the renderer loom never changes when your
interface does.

## Highlights — what is unusual here

- **Three deployment modes, one page tree.** `App(mode="dynamic" | "hybrid" | "static")`: pure
  WebSocket, cached structure frame + WebSocket, or cached frame + POST uplinks (no socket, no auth).
  `@app.page(..., pure=True)` declares what can be cached; hybrid boots from a CDN-served frame
  before any socket opens, and static turns the same page into a socket-free HTML/JSON service.
- **CDN-native by construction.** The cached unit is a content-addressed **structure frame**
  (`<hash>.acc`, where the hash is a 128-bit content digest — sha256 truncated to 16 bytes, base64url,
  22 characters; binary `acc` by default, `App(cache_codec="json")` for readable JSON) — immutable
  forever, written to S3 under `prefix`, read through a CDN at
  `cdn_base`/`cdn_prefix`, and reached through a 30-second 302 lookup. No build step and no purge:
  invalidation (`app.snapshots.delete` / `delete_route` / `clear`) drops an index entry, new content
  hashes to a new URL. Ships as the `extensions/s3_cache` extension (`reflux[s3]`).
- **MVVM in the backend.** Dependency-tracked signals, computed values, effects and slots run next
  to your model; the page is a projection of the connection's state. No client-side model, no API
  translation layer, no virtual DOM and no tree diff — a change re-runs exactly the readers that
  looked, and writes one slot operation. `@app.island` gives repeated regions their own scoped MVVM.
- **Dynamic interfaces, not templates.** A small closed vocabulary (18 accrete node types, eight
  wire actions) builds live pages: fine-grained `set`/`patch`/`append`/`move` frames, streaming text
  via `patch(op="append")`, rows keyed by identity, drag & drop, uploads, and module hosts for
  charts, 3D viewers, editors and graphs. Nothing is compiled per app.
- **AI-native surface.** One small machine-readable spec (`profile/profile.json` +
  `schema/accrete.schema.json`) generates typed SDKs for Python and Rust; both sides validate a
  closed key set, so an AI (or a person) edits UI and behaviour in one backend language and a typo
  is a constructor/boundary error rather than a silent failure. The reference `/chat` page ships
  streaming, stop, single-flight and an OpenAI-compatible SSE seam (`Scripted` offline by default).
- **Zero client build, one state, two SDKs.** A self-contained wheel carries the page and the wasm
  renderer — no npm, no bundler, no per-app JavaScript. Python and Rust producers emit byte-identical
  frames from the same generated spec (`gate_t10` compares them).

## The three parts

| part | lives in | does |
|---|---|---|
| producer | your code, Python or Rust | builds nodes + frames with a generated SDK |
| host | `reflux/app.py` | serves the page, owns devices, routes, the uplink registry |
| page | `www/` | static shell + `reflux.js` runtime + the renderer loom (installed, not committed) |

The wire between them is one dialect: accrete's nine actions, and a frame **is** the array of them —
no envelope (the renderer decodes nothing else). `reflux/wire.py` is that layer, and it is the only
place a frame is built.

## Why the page is drawn here

Interaction is the hard half of a UI. Drawing a document is a pure function; keeping a live screen
in agreement with a live model — while it changes from clicks, timers, a socket, a database — is
where applications rot. Every framework answers one question: when the model changes, what redraws,
and who decides?

The answer here is **dependency tracking**, in the MVVM sense: a value records who read it (a
`Computed` or an effect subscribes by reading), and a change re-runs exactly those readers; a value
bound to a slot writes that slot, and the renderer redraws the nodes reading it. Two fine-grained
hops, and neither of them is a tree diff: nothing declares its dependencies, so nothing can declare
them wrong — no dependency array drifting away from the code, no virtual DOM to reconcile, no "and
remember to update the label too". An equal write is not a change, so a draw that writes the same
value sends nothing at all. A list keeps its identity by row id, so a reorder is one `move`
operation, not a rebuild.

What is unusual is where that machinery runs: **in the backend.** The page owns nodes and slots, not
your domain, so there is no client-side model to keep in agreement with the server's. A handler sits
next to the model it changes and can do what that side can do — query, call a model, walk a graph —
then write the values it just read:

```python
@app.on(slots / "row" / "remove")
async def remove(ctx, frame):
    await items.delete(frame["id"])    # `items` is yours: a repository, a session, an HTTP client
    rows.value = await items.all()     # whatever reads `rows` redraws; nothing else is told
```

The familiar alternative is a client application plus an API between the halves. It works, but the
interaction problem does not go away — it becomes keeping two models in agreement: a JSON shape per
screen, a translation from the domain object into it, another into view state, and a second place
where "what the screen shows" can be wrong. The split also decides *where* an interaction can be
answered: what the server remembers needs a round trip through that contract, and what already sits
on the client is a copy that can drift.

Here there is no copy. The screen is a projection of this connection's state, the state is the
application's own objects, and the function that answers a click is the function that changes them.

What it costs, plainly:

- one round trip per interaction — no optimistic update unless you write one, and no offline
- the screen freezes while the connection is down: the socket's own heartbeat notices, a reconnect redraws
- the renderer is one wasm with a fixed vocabulary, and the interface is built from what it draws
- each interaction is a Python call — `async` (ADR 0002) and cheap, but a slow query is still slow

The trade is one state, one language, and one place where an interaction is answered. The decision
is recorded in `docs/adr/0006-the-page-is-the-backend.md`.

## Install

    pip install reflux            # or: uv add reflux

The wheel is self-contained: it carries the page (`reflux/www/`) with the renderer loom
inside it, so a server started from an installed reflux serves pages without a network request and
without any build step on your side.

    python3 -c "from examples.zh.demo_app import app; app.serve_forever(8000)"

The loom is put in **while the wheel is built** (`hatch_build.py`): a bundle already installed under
`www/static/vendor/fluxen/` is kept, otherwise the newest renderer release is fetched, and then `www/` is
copied in as `reflux/www/`. A wheel built on a machine with no bundle needs the network once; running one
never does.

From a checkout, the same thing is one command and no build: `python3 tools/vendor.py fetch` puts the
loom at `www/static/vendor/fluxen/`, and the server serves the repository's `www/` directly.

## Requirements

- Python ≥ 3.11 and `pydantic` 2 — the generated type layer is pydantic models
- `cargo` only if you want to build the Rust SDK

Everything except the SDK's type layer is standard library.

## The renderer loom

The page runs a WebAssembly renderer that belongs to another repository (fluxen), so it is **not
committed here** — a 3 MB wasm with a content-hashed name is not something a diff can review. What is
committed is the tool that installs it, and the file it writes on the way:

```
tools/vendor.py          fetch | build | install — one output layout
www/static/vendor/fluxen/versions.json   written on install; every gate reads it
```

```bash
python3 tools/vendor.py fetch                          # the newest release (no Rust needed)
python3 tools/vendor.py build --fluxen ../fluxen       # trunk build a fluxen checkout, then install
python3 tools/vendor.py install --dist ../fluxen/examples/renderer/dist   # adopt an existing build
```

`fetch` installs four files — the JS glue, its wasm, `assets/trait.css` (the shared traits) and
`assets/component.css` (component-only rules, fluxen ADR 0093) — and
writes `versions.json` with the rev plus a sha256 and size per file. The gates compare against that
file over HTTP (`gate_t0`), so a stale or hand-edited loom fails as a red gate rather than a page
that half-loads.

There is nothing to publish here: the releases belong to fluxen (`orbsh/fluxen`, tags `v*`), and
`fetch` resolves the newest one when it runs. Bumping the renderer is therefore two steps —
`build --fluxen ../fluxen` locally to run the browser gates against the new loom, then a `fetch` (CI
does it on the next push) installs the release fluxen cut for that revision. Nothing in this
repository records a revision to agree with: `versions.json` says which one landed. CI
(`.github/workflows/tests.yml`) does exactly that on every push — install the newest release, run the
suite, check the SDK against the schema. The module media (monaco, mermaid, 3d-force-graph, …) is not
in the loom — frames that name those fetch them, so it stays ~3 MB.

## Try the reference app

```
python3 -m examples.zh.demo_app --port 8000        # 在仓库根目录
python3 examples/zh/demo_app.py --port 8000        # 任意目录（脚本自己回到模块形态）
```

Open <http://127.0.0.1:8000/>. It has one of each shape an application needs: an input that echoes,
a list you can add to, remove from, and drag onto an archive frame, a loom that submits several
fields at once, and a shell with a nav over three routes — `/` (that vocabulary, laid out as cards),
`/about`, and `/demo`.

`/demo` is the walkthrough (`examples/zh/demo/page.py`): fluxen's own demo story — two charts, three
radars, a review table, two 3D models, a code editor and a relationship graph that grows as the story
goes — played inside this framework. It is four regions that each read one slot, and a floating
button in the window's corner plays, pauses, resumes and replays it. The story's text, chart specs
and graph are `examples/zh/demo/scene.py`; the module hosts it draws with (g2chart, the two viewers,
the editor, and the forcegraph module) are mounted by the page itself, from `www/static/vendor/` or
a fluxen checkout (`REFLUX_ASSETS` overrides the path). The line's later days arrive as
`demo.trend_updates` rows, which g2chart's `apply` appends; the data slot is the initial snapshot only.

Two tools tell you what a running app declared:

```
@app.hooks.inspect("/v1/inspect")                                 # the app's declaration, as JSON
def inspect(data):
    return data                                                   # or a subset, or (403, {...})
```

## Your first app

Roughly twenty lines, and every one of them is used:

```python
from reflux.site import app
from reflux.sdk import h


# `reflux.site.app` is the deployment's app: one per process, built when that module is imported —
# `import reflux` alone builds nothing. A test, or a process that wants a second one, asks for a fresh
# instance with `create_app()`.


@app.page("/", title="Hello")
def home(ctx, match):
    return h.frame(
        h.text("Hello", variant="heading-1"),
        # a field's exit is its group: the loom holds the sink, the field only names its key
        h.loom(h.input(tag="name", id="name"), dest={"value": ctx.slot / "name" / "change"}),
        h.text(slot={"value": ctx.slot / "echo"}, id="echo"),  # a slot: the `data` table's name
    )


@app.on(app.slot / "name" / "change")
def on_name(ctx, frame):
    (ctx.slot / "echo").set(h.text(str(frame["data"])))   # one frame: set the `echo` slot


if __name__ == "__main__":
    app.serve_forever(8000)
```

What the pieces are:

- **`@app.page("/")`** declares a page on that app's table, right above its handler — the only way a
  route is declared. The handler **returns** its node; the
  framework wraps it in the markers, writes it into the `routes` slot, and `create`s the shell around
  it. Data the page reads is a slot, seeded with a send: `(ctx.slot / "rows").append(row)` (what `demo_app`
  does, so its rows arrive before the structure that reads them). `ctx.page(*content)` is the other
  way to give a page — it draws instead of returning, which is what a handler driving a delivery by
  hand (`@app.on`) reaches for; a handler does one or the other, and doing both is a startup error.
- **`markers.page(path, title, *children)`** is what `ctx.page` builds: the two markers the page runtime
  mirrors into the address bar and the tab title, then your content. It is a convention, not a wire type
  — reach for it directly only when you are assembling a page by hand.
- **`h.*`** are the generated constructors: one per accrete type, named after the wire's own `type`
  values. `h.text(slot={'value': …})` reads a slot and `h.loom(…, dest={'value': …})` speaks to a dest — both take a
  handle from `ctx.slot`, never a string. A field has no exit of its own: `tag` makes it a member of
  the enclosing loom, and the loom owns the address (`attrs.submit` says when, `attrs.reset` what
  its fields become afterwards, `attrs.sends` how many times it may send). A handle nests: `ctx.slot / "chat" / "send"` is the name `chat.send`, so a
  page's slots and its uplinks read off the same view.
- **`@app.island()` + `h.island(fn, key=...)`** are how a repeated live region gets its own MVVM: one form per message, one editable row, one card with its own submit state. The island receives `(scope, props)`; `scope.signal("field", value)` creates per-instance state below the page path and the instance key, so two keys never share a signal. `scope.ctx` is the delivery, and `scope.dispose()` drops the cells and views when the instance leaves the tree. The island expands to ordinary nodes — no wire type, no renderer change. Nested islands scope below their parent. A handler that emits a view later calls `ctx.island(fn, key=...)`; `docs/adr/0007-islands.md` is the full decision. Adding `pure=True` (`@app.island(pure=True)`) makes the island a fragment cache entry: on a pure page in hybrid/static mode `h.island(...)` leaves a slot placeholder and the island is materialized as its own content-addressed `set(slot, node)` blob, keyed by island name + canonical props, listed in `/_reflux/manifest/<path>` and fetched via `/_reflux/fragment/<name>/<hash>` (ADR 0012).
- **`@app.on(app.slot / "name" / "change")`** is the only way an uplink frame reaches your code — the handle
  is the app's own table, so the page that sends to the dest and the handler that answers it are one
  name (`@app.dests.register(name)` is the same declaration spelled at the registry). An
  unregistered name is refused and counted — never dispatched dynamically.
"- **`ctx.emit(*ops)`** is exactly one frame, flushed in order — a handler's only way to speak.
- **A slot is an object.** `ctx.slot / "status"` and `ctx.slot / "chat" / "send"` hand out a `Slot`; its verbs
  are the wire's: `.set(node)`, `.append(node)`, `.patch(path, value, op=)`, `.remove(id)`. The name is
  written once, and a name is *built* (`/`), never an attribute: a typo is an `AttributeError` on that
  line, not a slot nobody writes. Static completion needs a declared name table, which is not built yet. `with ctx.turn():` collects several writes into one frame.
- **Nothing returns.** An uplink handler says `ctx.emit(...)`; a page handler says `ctx.page(*content)`
  and the app composes the frame (shell once, then the `routes` slot) — including the two markers, so
  the address and the title are written once, on the route where they were declared. Only an HTTP route
  returns, because only HTTP is a request waiting for an answer.
- **`device.data`** is yours. The framework hands you a device per connection and never reads that
  bag: put the user on it after a login, and it dies with the socket.

Run it with `python3 myapp.py` and open <http://127.0.0.1:8000/>.

## Connections, and the HTTP side

A **device** is one connection, not one user: a browser tab is a device, a phone is another, and
whether two of them share anything is your bookkeeping. The framework keeps the table and nothing
else — `app.live()` (a snapshot), `app.device(id)` (one, by the id a handler was handed),
`app.evict(id=… | where=…, reason=…)` (close them, through the door a disconnect already uses),
plus the server-side heartbeat aiohttp runs on the socket: the page is pinged every 10 s and a peer that
stops answering is closed, which ends its device like any other disconnect.

Signing in is therefore not a framework event. Connect anonymously, draw a login loom when you need
one (it is a downlink message like any other), register the destination it posts to, and after your
own verification (`user = check_credentials(...)`, an external service, whatever) hang the result on
the connection and redraw:

```python
@app.on(app.slot / "login")
def on_login(ctx, frame):
    user = check_credentials(frame["data"])     # yours; may call an external service
    if user is None:
        ctx.emit(wire.set("form.error", h.text("wrong password")))
        return
    device.data["user"] = user
    device.draw()                               # one frame, now with an identity
```

The socket itself is a **route in a table**, next to whatever else you mount:

```python
app = create_app()                           # mounts == {"/ws": CHANNEL}
app.mount("/health", lambda request: "ok")   # Request in; Response, (status, body) or a body out
app.unmount("/ws"); app.mount("/socket", CHANNEL)   # move the channel
```

`Request` carries `method`, `path`, `query`, `headers` (lower-cased), `peer`, `body` and `user`
(resolved from `X-Reflux-Token` against `app.tokens`, None when anonymous); a route that raises
answers 500 and the server keeps serving. This layer is deliberately thin — reflux is not an HTTP
framework, and anything bigger belongs behind a real server.

An app that wants its own stylesheet declares one file or an ordered list —
`create_app(stylesheet="overlay.css")` or `create_app(stylesheet=["reskill.css", "overlay.css"])` —
and the framework serves them in order at `/_reflux/app.css` and links it into the page just before
`</head>`, after `trait.css`, `component.css` and `reflux.css`: a rule written in the same `@layer`
wins by order, so an app can override the renderer without owning or copying the page (ADR 0017).
A list keeps product layer (`reskill.css`) and deployment overrides (`overlay.css`) in separate files
under one link. No declaration, no link and no route; a missing file fails at startup.

Uploads (`h.upload(tag=…)`) use the same table, in one of two mutually exclusive modes
(ADR 0074, ADR 0014). Either register an async seam with `@app.hooks.reflux.upload`
(`(request, file: UploadFile) -> JSON value | Response`) and the framework mounts `/_reflux/upload`
behind a `UPLOAD` sentinel, parses the multipart body, and hands the endpoint path to the page — or
register `@app.hooks.reflux.upload_sign` (`async def handler(request, payload) -> JSON | Response`)
and the framework mounts `/_reflux/upload/sign` behind a `SIGN` sentinel: the page posts
`{id?, name, size, type}`, gets `{url, method?, headers?, key?}`, and PUTs the raw bytes straight to
that URL (object storage never receives them through reflux). `/_reflux/boot` reports
`{"upload": {"url": …}}`, `{"upload": {"sign": …}}`, or `null`; no mode means no route, and the
renderer keeps the field disabled. `App(max_upload=…)` caps the body size (default 32 MiB). The
`extensions/s3_upload` extension implements the signer for S3/OSS (see below).

## Deployment modes

One app, selected at startup with `App(mode=...)`:

| mode | first frame | uplink | requirements |
| --- | --- | --- | --- |
| `dynamic` | WebSocket (`create` shell + `set routes`) | WebSocket | none — today's default |
| `hybrid` | cached structure frame over HTTP, then WebSocket | WebSocket | route declares `pure` |
| `static` | cached structure frame over HTTP | POST `/_reflux/uplink/<path>[?query]` | every route `pure`, named `@app.on` landings, no auth; `/ws` answers 404 |

`@app.page(..., pure=True)` (or `pure={"query": ["page", "sort"], "mod": 100}`) declares the structure frame
cacheable; `query` is `False`/absent (no query in the key), a list of declared parameter names (only those
join the key; undeclared parameters do not) or `True` (the whole query string joins the key — the legacy
form). `App(mode="hybrid", cache_dir=…)` materializes the structure frame (`create` shell +
`set routes`) of every `@pure` route and serves it content-addressed — `GET /_reflux/frame/<path>[?query]`
(short cache, 302) redirects to the blob URL — and the page runtime fetches it before opening the
socket; `hello` carries `snapshot: <hash>` so the socket sends only the dynamic seeds. In-app
navigation in hybrid mode fetches `GET /_reflux/page/<path>[?query]` (short-cache 302 to the
page-half blob under its own hash; the structure without the root `create(shell)`, only the
`routes` ops), mounts it into the existing shell without a full reload, and tells the socket the
page snapshot hash; a static pure page then needs no live draw at all, while a dynamic page gets
only its seeds over the socket. `App(mode="static")` has no socket: uplinks POST one `Outflow` in
and one action list out. Cached blobs are binary `acc` frames (`.acc`, `application/octet-stream`)
by default; `App(cache_codec="json")` opts into readable JSON (`.json`, `application/json`). The
cache directory defaults to `.reflux-cache/`;
`App(audit_interval=…, audit_disable_after=…)` configures the audit (background, per-key adaptive
interval: success doubles the factor, failure halves it; interval = base × factor; a cached hit
still returns immediately while the comparison runs). `@app.island(pure=True)` reuses the same cache for
fragments: the page keeps a slot placeholder, `/_reflux/manifest/<path>` lists fragment entries and
`/_reflux/fragment/<name>/<hash>` resolves to a content-addressed single-op blob; invalidate one
island with `app.snapshots.delete_fragment(name, key?)`. Design: `docs/ideas/static-materializer.md`
and `docs/adr/0012-fragment-level-cache.md`.

## CDN-native architecture

The cached-frame mechanism is shaped so a CDN can sit in front of the app server for immutable
content while the origin keeps only the mutable routing and live channels. There is no build step
and no purge call: every structure frame is stored under its content digest (sha256 truncated to 16
bytes, base64url, 22 characters), so a page change is a new URL.
That split is why the frame and page entries answer with a short-cached `302`, not a `200` body:
a client only knows the route address, not the content hash (the entry may be cold or the content
may have changed), so the mutable address stays a tiny origin alias that resolves route → current
hash and redirects to the immutable blob URL. Returning `acc` directly from the address would put
bytes behind a mutable URL that needs short TTLs or purges and stays on the origin read path.

### A mall page where only the price changes

`/goods/{gid}` sells one product to every member. The name, description, layout and "Add to cart"
button are identical for everyone; only the price depends on the member tier, and it changes while
the page is open.

```python
from reflux import signals
from reflux.sdk import h

GOODS = {"1": {"name": "Mechanical keyboard", "desc": "87-key · hot-swap"}}
PRICE = {"1": {None: "99.00", "gold": "79.00", "silver": "89.00"}}

@app.page("/goods/{gid}", title="Product", pure=True)
def goods(ctx, match):
    item = GOODS[match.params["gid"]]
    tier = (ctx.session or {}).get("tier") if ctx.user else None
    price = signals.Signal(PRICE[match.params["gid"]][tier]).bind(
        ctx.slot / "goods" / "price"
    ).view(lambda value: h.text(f"¥{value}"))
    return h.frame(
        h.text(item["name"], variant="heading-1"),
        h.text(item["desc"], variant="muted"),
        h.frame(slot={"value": price.slot}, id="goods-price"),
        h.loom(h.button("Add to cart"), dest={"value": ctx.slot / "goods" / "cart"},
               submit=["button"], id="goods-cart"),
    )


def set_price(new_price: str) -> None:
    for device in app.live():                    # a price change reaches every open tab
        (app.context(device).slot / "goods" / "price").set(new_price)
```

What the CDN sees:

- The structure frame is identical for anonymous, gold and silver members, so `/goods/1` hashes to
  one digest and every member reads the same immutable object from the CDN.
- The seed frames (`¥99.00`, `¥79.00`, `¥89.00`) are slot writes, not structure, so they never enter
  the cache; hybrid sends each member's seed over the socket after `hello` carries the hash.
- When the price changes, one `set goods.price` frame updates the price node in each open page —
  the CDN blob, its hash and the route index are untouched. No rebuild, no cache busting, no purge.
- Only a change to the name, description, layout or button changes the structure frame's hash: that
  produces a new URL and a new blob, while the old blob stays valid for pages still finishing on it.

In a traditional setup this simple case needs code built around the split: either bake price into
HTML/SSG output (per-tier cache variants, rebuild or purge on every price change), or cut the page
into fragments/ESI/edge placeholders plus a client-side hydration layer that fetches price, owns its
state and patches the DOM, then add a websocket or polling client just to update one number. Reflux
gets it from the same page function because the structure frame and the slot write are already two
different things: the cache holds the first, the live channel carries the second.

### Three planes

| plane | who serves it | what lives there | cache |
| --- | --- | --- | --- |
| origin (reflex app) | `/`, `/_reflux/boot`, `/_reflux/frame/<path>`, `/ws`, `/_reflux/uplink` | HTML shell, boot config, route to hash lookup (302), live channels, uplinks | `no-cache`; only the 302 is short-cached (`public, max-age=30`) |
| blob store (S3-compatible) | written by the origin, read by the CDN | `<prefix><hash>.acc` structure frames, `Content-Type: application/octet-stream`, `Cache-Control: public, max-age=31536000, immutable` | immutable, forever |
| CDN edge | in front of the blob store | `<cdn_base>/<cdn_prefix><hash>.acc` | immutable + edge TTL |

```
browser ──GET /goods/1──────────────► origin: HTML shell (no-cache)
browser ──GET /_reflux/frame/goods/1► origin: 302 Location: <cdn_base>/<cdn_prefix><hash>.acc (max-age=30)
browser ──GET <cdn_base>/<cdn_prefix><hash>.acc► CDN ──miss──► S3 object
browser ──WS /ws or POST /_reflux/uplink/...► origin: only slot writes / uplinks travel here
origin  ──PUT s3://<bucket>/<prefix><hash>.acc──► S3 (on first materialization)
```

The page runtime follows the 302 and reads the frame from the CDN (CORS on the CDN must allow the
page origin). The origin's `/_reflux/frame/...` answer is the only mutable piece in the cached
path; the blobs themselves are never rewritten. Hybrid keeps the WebSocket for seeds and uplinks;
static replaces it with one POST per uplink and serves no `/ws`.

Blob storage is authoritative: an index entry says the blob exists, so the lookup path never probes
the blob store (or a CDN) for existence — a missing blob is answered 404 by the actual download.
The CDN is an origin-pull cache in front of the S3 or local blob store; the origin never pushes or
preheats it (ADR 0013).

### Configuring S3 + CDN prefixes

Blob storage is an extension: `extensions/s3_cache` replaces the local `BlobStore` with an
S3-compatible bucket and points `blob_url()` at the CDN. Install `reflux[s3]` (boto3) and load the
extension before serving; `prefix` is the S3 key prefix and `cdn_prefix` is the URL path prefix
under `cdn_base`:

```python
from reflux import App, extensions

app = App(mode="hybrid")
extensions.load(
    app,
    roots=["extensions"],              # the directory holding s3_cache/
    enabled=["s3_cache"],
    settings={"extension": {"s3_cache": {
        "bucket": "my-reflux-cache",
        "prefix": "deploy/cache/",      # S3 key: <prefix><hash>.acc
        "cdn_base": "https://cdn.example.com",
        "cdn_prefix": "/reflux/cache/", # URL: <cdn_base>/<cdn_prefix><hash>.acc
        "region": "eu-west-1",          # optional; endpoint_url/path_style for S3-compatible stores
    }}},
)
```

`bucket` and `cdn_base` are required; `prefix` and `cdn_prefix` default to empty (bucket root,
CDN root). Credentials come from boto3's normal chain (environment, instance role, config file),
not from the extension config. Without the extension, blobs stay in `.reflux-cache/` (or
`cache_dir=...`) and `/_reflux/frame/...` redirects to the origin's `/cache/<hash>.acc`. Suffixes
and Content-Types follow `App(cache_codec=...)` (`acc` default; `json` gives `.json` /
`application/json` in both the origin and S3).

### Direct uploads into S3 (the `s3_upload` extension)

User files can skip the app server entirely: the `extensions/s3_upload` extension implements
`reflux.upload_sign` with boto3, so the page asks reflux for a short-lived presigned PUT URL and
sends the bytes straight to the bucket (S3, or OSS through `endpoint_url` + `path_style`). The
signing request is still one small JSON POST to reflux — credentials never reach the page.

```python
from reflux import extensions

extensions.load(
    app,
    roots=["extensions"],
    enabled=["s3_upload"],
    settings={"extension": {"s3_upload": {
        "bucket": "my-uploads",
        "prefix": "incoming/",                # key: <prefix><random>-<safe filename>
        "region": "cn-hangzhou",              # optional
        "endpoint_url": "https://oss-cn-hangzhou.aliyuncs.com",  # S3-compatible endpoint
        "path_style": True,                   # optional
        "expires": 600,                       # presigned URL lifetime, seconds
        "require_user": True,                 # default: refuse anonymous sign requests (401)
    }}},
)
```

The object key is generated server-side (never taken from the client). The field record's `value`
is `{"key": "<object key>"}`. The presigned PUT signs `Content-Type`, so configure bucket CORS for
the page origin and PUT, and send the same header the sign reply names; a presigned PUT does not
enforce a maximum object size (use a bucket policy or a PostObject policy if you need one).
Credentials come from boto3's normal chain. To sign for anything other than S3, register
`@app.hooks.reflux.upload_sign` yourself with the same answer shape. Full usage (config fields,
bucket CORS, auth, troubleshooting): `extensions/s3_upload/README.md`.

### Invalidation without purging

`app.snapshots.delete("/goods/1")` drops the route-key entry (with a query when the route declares a query
key: `pure={"query": [...]}` matches by the declared names, `pure={"query": True}` by the whole query
string); `app.snapshots.delete_route("/goods/{gid}")` drops every parameter key for a
route pattern and clears its audit state; `app.snapshots.clear()` drops every entry. Only the mutable
index is touched — blobs stay in place. The next request materializes the page again, and changed
content hashes to a new URL; CDNs never need a purge, and an already-cached 302 points at the old
immutable blob for at most its 30-second TTL. The route index is in memory per instance; a
multi-instance deployment shares the bucket/CDN (every instance hashes the same pure page to the
same key, and writes are idempotent) and should invalidate each instance's index or supply a
shared `RouteIndex`. See `docs/ideas/static-materializer.md` for the full design.

### Example data extension: `openalex`

`extensions/openalex` is the example that combines a public JSON API, a large local data cache and
`pure` routes. It registers its own pages through `api.app.page(...)` (the core `ExtensionAPI`
only owns hooks); no database is queried at render time from the network — `refresh.py` downloads
OpenAlex Works (`GET https://api.openalex.org/works?per-page=200&cursor=*`, public, no key) into a
local SQLite file (`.cache/openalex/works.sqlite3` by default), and handlers read only that file.
The two caches stay separate: the SQLite file is mutable upstream data; `.reflux-cache/` holds the
immutable acc structure frames materialized from it.

```bash
python3 extensions/openalex/refresh.py --pages 5 --per-page 200   # fill the local data cache
python3 extensions/openalex/serve.py --port 8000                  # hybrid App with the extension
# open /works, /works/page/2, /works/{work_id}, or the stress frame /works/bulk/5000
```

Routes: `/works` and `/works/page/{page}` (paged list, 24 per page by default), `/works/{work_id}`
(one record + reconstructed abstract), and `/works/bulk/{count}` (text-only rows for measuring large
acc frames). All are `pure=True`; links are relative under `<base href="/">` so each page load goes
through `/_reflux/frame/...` → `/cache/<hash>.acc` instead of a live WS draw. After a refresh,
invalidate the frame index (`app.snapshots.delete_route("/works/page/{page}")` and the detail
route), or restart/reuse a fresh frame cache; `[extension.openalex]` overrides `cache_path`,
`page_size` and `max_bulk`.

## The wire

Nine actions. A frame **is** the list of them — a bare JSON array, with nothing wrapped around it. An
address inside the tree is a `slot` (`""` = the layout root); an uplink's landing point is a `dest`
(`Outflow.dest`; a `sink` is the `Bind` that names it) — two words, because the directions are not
symmetric: one writes into a place in the page, the other names a target on the host. `event` stays
with the DOM and with the host's own events; it never appears on this wire:

| action | payload | meaning |
|---|---|---|
| `create` | `slot: ""`, `data` (a node) | replace the layout root |
| `set` | `slot`, `data` | replace the node in a data slot |
| `append` | `slot`, `data`, `position?` | add a row to a list slot |
| `move` | `slot`, `id`, `position` | reorder one row by identity |
| `remove` | `slot`, `id` | drop a row by identity |
| `patch` | `slot`, `path` (JSON Pointer), `op`, `value`, `id?` | change one value inside the addressed plane |
| `tmpl` | `name`, `params`, `data` (a node tree or one action, or its JSON text) | register a template: a tree or an action with `$name` holes and the names it takes; a body naming an `action` is an op template, one naming a `type` is a node tree |
| `stamp` | `name`, `data` (one parameter map, or a list of them) | instantiate an op template at this position: one map → one action, a list → a batch spliced in wire order |
| `empty` | — | a no-op, for keeping a frame's shape |

Rules the framework enforces rather than documents and forgets:

- one turn is one frame; **1024 operations** per frame (`reflux/protocol.py`)
- every node id is unique **within one tree** — a list renders by key, so a repeat is a half-drawn list
- `position = 0` means "the tail" and is left off the wire
- a frame is an array; an object is refused at both ends (the envelope belongs to the host, not the wire)
- uplinks are `{dest, id?, data}`; the reserved `reflux:` prefix belongs to the framework
- `connect` / `location` / `disconnect` are the host's events, not addresses: a client that sends
  one is refused whole (it cannot claim a connect that never happened)

## Two SDKs, one specification

`profile/profile.json` says which types are exposed and what each one's keywords are;
`schema/accrete.schema.json` is the wire's snapshot. Both SDKs are generated from those two files,
which is what makes the second language a translation of the same thing rather than a second dialect.

```
python3 tools/gen_sdk.py            # regenerate Python + Rust builders
python3 tools/gen_sdk.py --check    # drift gate: exits 1 when disk disagrees with schema + profile
cd sdks/rust && cargo run --bin frames   # the reference app's frames, as JSON lines
```

Generated: the node builders (`reflux/sdk/types.py`, `reflux/sdk/builders.py`,
`sdks/rust/src/types.rs`). Hand-written in both languages: the frame layer (`reflux/wire.py`,
`sdks/rust/src/wire.rs`) and the page markers. The spec owns *what you may build*; it does not own
the shape of a frame.

`python3 tools/gate_t10.py` builds eight frames with each SDK and compares them **byte for byte**.

## The reference app: one page per file, in two languages

`examples/` holds the same application written twice — not one tree with a translation table on top:

```
examples/zh/   UI, comments and docstrings in Chinese      python3 -m examples.zh.demo_app --port 8000
examples/en/   UI, comments and docstrings in English      python3 -m examples.en.demo_app --port 8001
```

Both serve the same four pages, and both can run at once (each tree declares its own route table, so
`/` in one is not `/` in the other). The trees are byte-for-byte the same code apart from their words:
`tests/test_two_trees.py` draws every page in both and compares the node ids, then checks that no
Chinese survives in `examples/en/` and no English docstring survives in `examples/zh/`.

Each tree is one page per file:

```
demo_app.py     the app, its shell, `/` (the vocabulary, as cards) and `/about`; `/status`
demo_slots.py   the app's two accessors (`slots_of`, `table`) and the nav's addresses
demo_chat.py    "/chat" — a conversation per connection, streamed, stoppable, refusable
demo_counter.py "/counter" — the API on the most ordinary page there is: a number, three buttons, an
                input, a capped history; state per connection, handlers as closures
demo/page.py    "/demo" — fluxen's own walkthrough, played by a floating button
demo/scene.py   the walkthrough's text, chart specs and graph
chat_model.py   the model seam: `Scripted` (offline) or an OpenAI-compatible SSE client
```

A page declares its route where it is written, and its handlers beside it — the declaration and the
thing it draws are one thought:

```python
# examples/zh/demo_app.py
@app.page("/", title="演示")              # "/" and "演示" are the page's: the framework writes the markers
def home_page(ctx, match):
    return h.frame(h.text("演示", variant="heading-1"), ...)
```

`h` is the vocabulary (`from reflux.sdk import h`), named the way front-end code names it. Two entry
points, and the difference is where the page comes from: `h.frame(...)` is a page a person writes — each
node type keeps its generated signature, so keywords complete and a typo is a `TypeError` at the line;
`h.node(("frame", props, children))` is a page that *is* data — a chip described by a payload, rows read
from a slot — and its props are still the builder's own keywords, so the refusals survive.

A handler for a page's own event is written beside the frame that sends to it, as a closure. The
closure is handed the event's value and holds its slots; the framework names it when the page is drawn:

```python
@app.page("/", title="演示")
def home_page(ctx, match):
    slots = slots_of(ctx)

    def echo(value):                      # a loom submits its pack: {tag: value}
        (slots / "echo").set(h.text(value.get("name", "")))

    def add_row(value):
        (slots / "rows").append(row_node(...))

    return h.frame(
        h.loom(h.input(tag="name"), dest={"value": echo}, submit=["enter"]),
            # a button has no exit of its own: a press submits the loom, which owns the sink, the
            # payload and the id (ADR 0039 §2a)
            h.loom(h.button("加一行"), dest={"value": add_row}, submit=["button"]),
            h.text(slot={"value": slots / "echo"}),
        )
    )
```

A slot holds a node, and most slots hold one *value* — a number, a line of text. That decision is a
**view**, declared on the signal that owns the value, so the writes take values and the node's id and
variant are written in one place:

```python
count = Signal(0).bind(slots / "counter" / "count").view(
    lambda value: h.text(str(value), variant="heading-1", id="counter-value")
)

count.value = 3                        # the view makes the node
count.slot.set(h.text("3"))            # already a node: goes through untouched
```

A value that must outlive the connection says so — `.store(key)` keeps it in the delivery's own data
for an anonymous connection, and in `app.store` by user id once the connection has one:

```python
step = Signal(1).store("counter.step")   # survives a redraw; a signed-in user keeps it across devices
```

Where those values live is the deployment's call — `app.set_store("sqlite", {"path": …})`,
`("okm", {"path": …})` (okm-py over okm-core's engines: fjall by default, or `"engine": "redb"` for a
single-file B-tree), `("kv", {"client": …})`, or the default `memory`. `("redis", {"host": …, "port": …})`
is accepted because deployments have it; it is a network hop in front of a number that outlives a redraw,
so it is the tolerated backend, not the recommended one.
The interface is two calls (`load(user, key)`, `save(user, key, value)`), so a KV engine, Redis and SQL
are three shapes of the same thing and no page changes. A named backend is an extra, not a dependency:
`pip install reflux[redis]` — the library itself stays `memory` plus the standard library's `sqlite`.
The `okm` backend needs okm-py (`import okm`); it ships wheels on okm's GitHub releases rather than a
package index, so it is installed beside reflux (`OkmStore` names it when it is missing or too old).
It stores each value in okm's dynamic segment as a structured `Variant` tree (okm ADR-0092), not as
JSON text, so a value must fit okm's JSON value model: null, bool, int in the `u64`/`i64` range,
float, str, list or dict.

`@app.on(slot)` stays for the landing points whose name must exist before any page is drawn: a slot
with **several sources**, an identity that belongs to a row rather than to the page, the framework's own
verbs (`reflux:login`), and events that outlive a page. A gate rides the landing point rather than the
handler — `dest={"value": gated(save)}` — because that is where the reader asks the question.

A page that lives in its own module cannot import the app (under `-m` the app module runs as
`__main__`, so importing it would build a second copy), so it takes the app as an argument and declares
its page as a call — `app.page("/chat", title="对话")(page)` — in the same `register` that hangs
its handlers:

```python
# examples/zh/demo_chat.py — the page, its route, its composer island and its uplinks
def register(app, slots):
    app.page("/chat", title="对话")(page)
    app.island()(composer)
    app.on(slots / "chat" / "send", on_send)
    app.on(slots / "chat" / "stop", on_stop)
```

- **The shell is drawn once.** The first frame is `create(shell)` plus the page in the `routes` slot;
  every page turn after that writes only that slot, so the nav is never sent twice. Declare no shell
  and the framework supplies one — a single full-screen `routes` — so a page lands in that slot either
  way, which is why `demo_app` could grow a nav without touching a page.
- **A chart is a canvas with a spec.** `h.canvas(value=<G2 grammar>, url="/assets/g2chart/index.js")`;
  the module that draws it is a file, and `app.mount("/assets/g2chart", path)` is how a page gets the
  files its modules need — the walkthrough page does exactly that, for two charts, two viewers and an
  editor. A 3D viewport is the same node with another url: accrete has one module host, and which
  renderer it mounts lives in the url.
- **The address carries what the backend needs.** `hello` brings `path` and `query`, so `/chat` and
  `/?filter=…` open the right thing on the first frame; the URL belongs to the browser.
- **A page turn is one call.** `device.go("/chat")` moves that device's address and draws the page the
  way a click on a link would; `device.draw()` redraws where it already stands (a refresh, or after a
  login changed what the page should show). The address bar follows on its own, because the page says
  which address it is.
- **Three names belong to the host** — `connect` / `location` / `disconnect` — registered like any
  other name, and refused if a client tries to send them.
- **The socket is one entry in the HTTP table, and an operator's endpoint is another.**
  `@app.mount("/status")` puts a plain function next to `/ws`; it takes a `Request` and answers JSON,
  because a monitor asks a question that is neither a page nor a frame:

  ```python
  @app.mount("/status")
  def status(request):
      return Response(200, json.dumps({"devices": len(app.live()), ...}), "application/json")
  ```

  `mount` returns the function, so the name stays bound and the declaration sits on the handler. A `str`
  or `Path` as the second argument means a directory served file by file instead; the channel is
  `mount("/socket", CHANNEL)`.

```
python3 -m examples.zh.demo_app --port 8000         # /、/about、/chat、/demo
python3 tools/gate_t9.py                         # the reference app: 15, over a socket and in Chromium
python3 tools/gate_chat.py                       # the chat page: 12 — streaming, stop, refusals, the window
python3 tools/gate_demo.py                       # the walkthrough page: 19
```

The chat's model is one method (`Model.reply`). `Scripted` runs offline and deterministic — the
default, so the demo needs no key; `OpenAI` speaks the OpenAI-compatible SSE form and is configured by
`OPENAI_BASE_URL` / `OPENAI_API_KEY` / `OPENAI_MODEL` (its reader is tested against a stub; it has not
been run against a live provider from this repo). Neither module is in git — `www/static/vendor/` is ignored, and 30 MB of 3D viewer is not an
example's business. Each is mounted from wherever it exists: a local copy under `www/static/vendor/`,
fluxen's deployed `crates/ui_leptos/assets/`, or the source `assets/modules/` tree. The page checks
those paths in that order; `REFLUX_ASSETS` overrides the source root. A local copy is optional:

```
cp -r ../fluxen/crates/ui_leptos/assets/g2chart www/static/vendor/g2chart
cp -r ../fluxen/crates/ui_leptos/assets/3dbrowser www/static/vendor/3dbrowser   # optional, 30 MB
```

A module that is not on disk is skipped; the rest of the page still draws.

## Verify

```
python3 -m unittest discover -s tests -t .     # 642 tests, no browser
python3 tools/gate_ingest.py                   # the two boundaries, over a real socket
python3 tools/gate_t0.py                       # the page's request set and asset hashes
python3 tools/gate_t2.py                       # every action, asserted in a real browser
python3 tools/gate_t3.py                       # the whole vocabulary, drawn and styled
python3 tools/gate_t4.py                       # typing, clicking, loom submits
python3 tools/gate_interval.py                  # the notched picker: fixed notches, fused card
python3 tools/gate_t6.py                       # address bar, history, deep links
python3 tools/gate_t7.py                       # devices: reload and death
python3 tools/gate_t8.py                       # what a bad frame does (and does not) do
python3 tools/gate_t9.py                       # the reference app end to end, auth included
python3 tools/gate_t10.py                      # Rust vs Python frames (needs cargo)
python3 tools/gate_chat.py                     # the chat page, over a socket and in a browser
python3 tools/gate_demo.py                     # the walkthrough page (charts, viewers, editor)
python3 tools/gate_settings.py                 # the options page: tokens, colour fields, persistence
python3 tools/gate_upload.py                   # the upload field: file chooser, XHR seam + direct S3 sign/PUT, loom pack, refusal, no-seam
python3 tools/gate_snapshot.py                 # hybrid + static snapshot cache end to end in Chromium
python3 tools/measure.py                       # bytes, DOM changes, first paint, CPU
```

Every gate needs the renderer installed first: `python3 tools/vendor.py fetch`.

The browser gates drive a real headless Chromium over CDP using only the standard library; the first
`cargo build` needs crates.io.

## Layout

```
reflux/            the host: app, devices, wire, ingest, routes, dests, cli
reflux/sdk/        the Python SDK — generated types/builders, hand-written parse/markers
www/               the page: index.html, reflux.js runtime, css (the renderer loom is
                   installed into www/static/vendor/fluxen/ by tools/vendor.py, not committed)
schema/ profile/   the wire's snapshot and this framework's selection over it
sdks/rust/         the second SDK, generated from the same two files
extensions/        extensions (s3_cache: S3 blob store + CDN read path; s3_upload: presigned direct uploads; openalex: example data cache + pure pages)
tools/             generators, gates, the CDP fixture, the measurement script, vendor.py
examples/          the reference app, twice: examples/zh (Chinese) and examples/en (English)
                   page (demo/), the model seam (chat_model.py)
tests/             everything that needs no browser
docs/              design and decision record (in Chinese)
```

## Docs

| file | what it is |
|---|---|
| `docs/DESIGN.md` | the design, including why each rejected shape was rejected |
| `docs/PLAN.md` | the ledger: what actually landed, and how each piece is re-verified |
| `docs/HANDOFF.md` | where things stand, what is deliberately missing, pitfalls already hit |
| `docs/adr/` | the decisions, one file each (in Chinese), including what each one rejected |
| `docs/PERF.md` | one measured run: frame bytes, DOM changes, first paint, server CPU |