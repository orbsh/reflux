/* reflux 的客户端 runtime —— 只碰浏览器的事实。
 *
 * 它不认识树、不认识帧、不碰 socket：上行走 `mount()` 返回的那只句柄（一个区域一个实例，一条通道），
 * 下行帧它一概看不见。
 * 它读的两个标记是普通节点（`placeholder` 会把节点 id 落到 DOM 上），由 SDK 的糖生成、由 reflux
 * 自己的样式表藏起来。它只镜像，不猜：没有标记就停在旧值。
 *
 * 页面挂在哪条前缀下由页面的 <base href> 说（现在是 "/" 即源站根）：标记里写的是**应用路径**
 * （"/b"），地址栏是挂载后的路径，换算只在下面 toApp / toBrowser 一处发生。
 *
 * 凭证是第三条标记（`reflux:token`），也是它替浏览器保管的唯一一件东西：框架说一次，它存下来，
 * 下次握手带上，空标记就没收。存的是浏览器自己的存储，所以刷新还是同一个用户——这正是 token 存在
 * 的理由；下行帧它看不见，凭证只能走标记。
 *
 * 第五件事是 `TOKENS` 那张表（ADR 0001 §3）：页面选项的成员被渲染器镜像成**挂载元素**上的 `data-<member>`
 * （fluxen ADR 0062 §5：一页可以有多个区域，各自的皮肤写在自己那棵子树里），
 * 而 CSS 读不到属性值——`attr()` 落不进 `var()`——所以把值变成 `--*` 必须有人做，做的人就是这里。
 * 表是**闭集**：表里没有的成员一概不碰（`sketch` 归渲染器，它按 `data-sketch` 画边框），值域校验
 * 也在表里，因为 `data-*` 是任何人都能写的面。
 *
 * 表里写的是**名字与种类**，不是"成员 → 变量"的对照：名字去掉 `--` 就是 trait.css 的令牌名，映射因此
 * 是一条规则。颜色成员存的是 `L C H` 三元组，`oklch(...)` 只在这里合成一次 —— 颜色空间是一个决定。
 */
const PATH_ID = "reflux:path";
const TITLE_ID = "reflux:title";
const TOKEN_ID = "reflux:token";
const TOKEN_KEY = "reflux:token";

// trait.css 的 `:root` 令牌面 -> 种类。表是白名单：成员不在表里，就不上色。变量名由成员名加 `--` 得到，
// 所以没有第二张对照表；加一个令牌是加一行（服务端那张表是同一份事实，测试钉着两边相等）。
const TOKENS = {
  "primary": "color",
  "on-primary": "color",
  "secondary": "color",
  "on-secondary": "color",
  "accent": "color",
  "on-accent": "color",
  "disabled": "color",
  "on-disabled": "color",
  "warn": "color",
  "on-warn": "color",
  "error": "color",
  "on-error": "color",
  "border-color": "color",
  "canvas": "color",
  "fg": "color",
  "bg": "color",
  "font-size": "length",
  "font-family": "font",
  "line-height": "number",
  "indent": "length",
  "pad": "length",
  "round": "length",
  "input-round": "length",
  "border-width": "length",
  "border-style": "keyword",
  "focus-width": "length",
  "shadow-opacity": "ratio",
  "blur": "length",
  "motion-duration": "duration",
  "motion-easing": "easing",
  "frame-fade-duration": "duration",
  "frame-fade-easing": "easing",
};

const KEYWORDS = new Set(["solid", "dashed", "dotted", "double", "none"]);
const EASING_WORDS = new Set(["linear", "ease", "ease-in", "ease-out", "ease-in-out", "step-start", "step-end"]);

// 区域根只覆写表里的叶子；有些叶子喂着 `:root` 上的派生值，而 `var()` 在声明处代入，
// 所以某组触发令牌被设置时，把对应派生值按 trait.css 的同一配方重写到区域根；清空后撤掉。
// `sketch` 的 `--surface: var(--bg) !important` 仍胜出。
const DERIVED_FROM_BASE = [
  {
    when: ["--fg", "--bg"],
    values: [
      ["--surface", "oklch(from var(--bg) calc(l + 0.02) calc(c * 0.5) h)"],
      ["--muted-fg", "color-mix(in oklab, var(--fg) 55%, var(--bg))"],
      ["--wash", "color-mix(in oklab, var(--fg) 12%, transparent)"],
      ["--ring", "color-mix(in oklab, var(--fg) 18%, transparent)"],
      ["--fade-in-out-color", "oklch(from var(--bg) calc(l + (0.5 - l) * 0.22) calc(c * 2) h)"],
    ],
  },
  {
    when: ["--pad"],
    values: [
      ["--pad-sm", "calc(var(--pad) * 0.2)"],
      ["--pad-md", "calc(var(--pad) * 0.6)"],
    ],
  },
  {
    when: ["--shadow-opacity"],
    values: [["--shadow-ink", "oklch(from var(--shadow-color) l c h / var(--shadow-opacity))"]],
  },
];

// 一个成员值 -> 这个成员该写进 `--*` 的东西。null 表示"不设"（空值）或"不合法"，两种都撤掉属性：
// 前者是用户的意图（回到样式表的缺省），后者是不猜一个近似的。
function tokenValue(kind, raw) {
  const text = raw.trim();
  if (text === "") return null;
  if (kind === "color") {
    const parts = text.split(/[\s,]+/).filter(Boolean);
    if (parts.length !== 3) return null;
    const [light, chroma, hue] = parts.map((part) => Number(part.replace(/%$/, "")));
    if (![light, chroma, hue].every(Number.isFinite)) return null;
    if (light < 0 || light > 1 || chroma < 0 || chroma > 0.4 || hue < 0 || hue > 360) return null;
    return `oklch(${light} ${chroma} ${hue})`;
  }
  if (kind === "number") {
    const value = Number(text);
    return Number.isFinite(value) && value >= 0.5 && value <= 3 ? `${value}` : null;
  }
  if (kind === "ratio") {
    const value = Number(text);
    return Number.isFinite(value) && value >= 0 && value <= 1 ? `${value}` : null;
  }
  if (kind === "length") {
    const value = Number(text.replace(/px$/i, ""));
    return Number.isFinite(value) && value >= 0 && value <= 64 ? `${value}px` : null;
  }
  if (kind === "duration") {
    const cleaned = text.replace(/ms$/i, "");
    if (cleaned.trim() === "") return null;
    const value = Number(cleaned);
    return Number.isFinite(value) && value >= 0 && value <= 5000 ? `${value}ms` : null;
  }
  if (kind === "easing") {
    const lowered = text.toLowerCase();
    if (EASING_WORDS.has(lowered)) return lowered;
    const match = /^cubic-bezier\(\s*([+-]?\d*\.?\d+)\s*,\s*([+-]?\d*\.?\d+)\s*,\s*([+-]?\d*\.?\d+)\s*,\s*([+-]?\d*\.?\d+)\s*\)$/.exec(lowered);
    if (!match) return null;
    const [x1, y1, x2, y2] = match.slice(1).map(Number);
    if (![x1, y1, x2, y2].every(Number.isFinite)) return null;
    if (x1 < 0 || x1 > 1 || x2 < 0 || x2 > 1 || y1 < -10 || y1 > 10 || y2 < -10 || y2 > 10) return null;
    return `cubic-bezier(${[x1, y1, x2, y2].map((n) => Number(n.toPrecision(12))).join(", ")})`;
  }
  if (kind === "font") {
    // A font stack is one value: no rule separators, no braces, one line, bounded length.
    if (text.length > 120 || /[{};<>]/.test(text) || /[\r\n]/.test(text)) return null;
    return text.replace(/\s*,\s*/g, ", ");
  }
  const keyword = text.toLowerCase();
  return KEYWORDS.has(keyword) ? keyword : null;
}

function paint() {
  // 属性 -> 自定义属性，一条规则对所有令牌（名字即变量名）。属性在挂载元素上，变量也写在那儿：
  // 自定义属性继承，所以挂载元素这棵子树里的东西都读得到，而另一个区域看不到。
  const root = region();
  for (const [member, kind] of Object.entries(TOKENS)) {
    const raw = root.getAttribute(`data-${member}`);
    const value = raw === null ? null : tokenValue(kind, raw);
    const variable = `--${member}`;
    if (value === null) root.style.removeProperty(variable);
    else root.style.setProperty(variable, value);
  }
  for (const group of DERIVED_FROM_BASE) {
    const active = group.when.some((token) => root.style.getPropertyValue(token) !== "");
    for (const [variable, value] of group.values) {
      if (active) root.style.setProperty(variable, value);
      else root.style.removeProperty(variable);
    }
  }
}

// "/" -> ""：<base> 的前缀本身，不带尾斜杠。
const base = (() => {
  const path = new URL(document.baseURI).pathname;
  return path.endsWith("/") ? path.slice(0, -1) : path;
})();

function toApp(urlPath) {
  // 地址栏 -> 应用路径
  if (base && urlPath.startsWith(base)) return urlPath.slice(base.length) || "/";
  return urlPath;
}

function toBrowser(appPath) {
  // 应用路径 -> 地址栏（"/" 要留住尾斜杠，否则挂在前缀下的页面会落到前缀外）
  return base + (appPath === "/" ? "/" : appPath);
}

// 这个页面的区域：`#main`。渲染器把选项镜像在这儿（`.data-<member>`），所以读它的也是这里，
// 不是 `document.documentElement`——那块是页面的，不是这张画的。
function region() {
  return document.getElementById("main") || document.body;
}

function marker(id) {
  const el = document.getElementById(id);
  const text = el ? (el.textContent || "").trim() : "";
  return text === "" ? null : text;
}

// 存储可能不可用（隐私模式、无存储的子框架）：拿不到就当作没有凭证，不抛。
function remembered() {
  try {
    return window.localStorage.getItem(TOKEN_KEY) || null;
  } catch {
    return null;
  }
}

function remember(token) {
  try {
    window.localStorage.setItem(TOKEN_KEY, token);
  } catch {
    /* 存不了：这条连接仍是绑定的，只是刷新之后要重新登录 */
  }
}

function forget() {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* 本来就没存 */
  }
}

function adoptToken() {
  // 标记在就照它办：有内容 -> 存，空 -> 没收。标记不在就不动（换一帧页面不等于登出）。
  const el = document.getElementById(TOKEN_ID);
  if (!el) return;
  const token = (el.textContent || "").trim();
  if (token === "") forget();
  else if (token !== remembered()) remember(token);
}

function markCurrent(path) {
  // 链接/导航项自己带着路径（`href`，旧的 `data-route` 也认）；当前页的那个标上
  // aria-current，CSS 据此用主题色。
  for (const el of document.querySelectorAll("a[href], [data-route]")) {
    const route = el.getAttribute("data-route") || el.getAttribute("href") || "";
    if (!route.startsWith("/")) continue;
    const active = route === path || (route !== "/" && path.startsWith(route.replace(/\/$/, "") + "/"));
    if (active) el.setAttribute("aria-current", "page");
    else el.removeAttribute("aria-current");
  }
}

function mirror() {
  const raw = marker(PATH_ID);
  // 标记里只认路径：带查询串/锚点的写法按路径处理（查询串是浏览器的，不是生产者的）
  const path = raw === null ? null : raw.split(/[?#]/)[0];
  if (path && path.startsWith("/") && toBrowser(path) !== location.pathname) {
    history.pushState(null, "", toBrowser(path));
  }
  markCurrent(path ?? toApp(location.pathname));
  const title = marker(TITLE_ID);
  if (title !== null && title !== document.title) document.title = title;
  adoptToken();
}

function where() {
  // 地址栏的两件东西一起交给后端：路径按应用路径换算，查询串原样（它属于浏览器，解释权在后端）。
  // 没有查询串时这个字段不写——帧里不写没有信息的东西，与 append 的 position 同一条规矩。
  const path = toApp(location.pathname);
  const query = location.search;
  const frame = query ? { path, query } : { path };
  // 凭证同理：没有就不写。服务端拿它把这条连接绑回同一个人，所以刷新不是换人。
  const token = remembered();
  if (token) frame.token = token;
  return frame;
}

let scheduled = false;
function schedule() {
  // 一帧里的多次改动合并成一次读，别对每一处 DOM 变更都跑一趟
  if (scheduled) return;
  scheduled = true;
  queueMicrotask(() => {
    scheduled = false;
    mirror();
  });
}

// 混合模式（docs/ideas/static-materializer.md）：首帧先取内容寻址的结构帧，随后开 WebSocket 接上
// 实时通道。传输钩子接管整条链路后，fluxen 不再调用 `hooks.open`（socket 归钩子所有），所以 hello
// 由这里在 WS open 时经 `ui.send` 发出，并带上刚渲染的结构帧哈希做版本对齐。
let hybridTransport = null;
let snapshotStatic = null;

function snapshotTransport(config) {
  let sink = null;
  let ui = null;
  let socket = null;
  let ready = false;
  let started = false;
  let hash = null;
  let retry = 500;
  let retryTimer = null;
  const backlog = [];
  let frameLoad = null;
  let navSeq = 0;
  let fragmentGen = 0;
  const frameUrl = base + config.entry + toApp(location.pathname) + location.search;

  // 片段清单与片段块：页面结构只带槽占位，纯 island 的内容按清单单独拉取后 push 到槽里。
  // generation 丢弃导航前的迟到片段，避免旧内容落到新页面。
  async function loadFragments(path, search, gen) {
    if (!config.manifest || !config.fragment) return;
    try {
      const response = await fetch(base + config.manifest + path + search);
      if (!response.ok) return;
      const body = await response.json();
      const fragments = Array.isArray(body && body.fragments) ? body.fragments : [];
      await Promise.all(
        fragments.map(async (item) => {
          if (!item || typeof item.entry !== "string") return;
          try {
            const reply = await fetch(base + item.entry);
            if (!reply.ok) return;
            const bytes = new Uint8Array(await reply.arrayBuffer());
            if (gen !== fragmentGen) return;
            if (sink && bytes.length) sink(bytes);
          } catch {
            /* 片段拉取失败：占位保持原样，不阻塞页面 */
          }
        })
      );
    } catch {
      /* 没有清单（非纯页面/旧源站）：页面照常工作 */
    }
  }

  function loadFrame() {
    if (frameLoad) return frameLoad;
    frameLoad = fetch(frameUrl)
      .then(async (response) => {
        if (!response.ok) return null;
        const bytes = new Uint8Array(await response.arrayBuffer());
        const fromUrl = (response.url.match(/\/([A-Za-z0-9_-]{22})\.(?:acc|json)(?:$|[?#])/) || [])[1] || null;
        return { bytes, hash: response.headers.get("X-Reflux-Hash") || fromUrl };
      })
      .catch(() => null);
    return frameLoad;
  }

  async function loadPage(path, search) {
    if (!config.page) return null;
    try {
      const response = await fetch(base + config.page + path + search);
      if (!response.ok) return null;
      const bytes = new Uint8Array(await response.arrayBuffer());
      const resolved = new URL(response.url, location.href);
      const fromUrl = (resolved.pathname.match(/\/([A-Za-z0-9_-]{22})\.(?:acc|json)$/) || [])[1] || null;
      return {
        bytes,
        // 页面入口 302 到页面半段哈希块；完整结构哈希随 Location 的 `structure` 参数带过来，
        // 重连 hello 仍要用它对齐整帧，`pageHash` 才是导航承诺的页面半段哈希。
        hash: resolved.searchParams.get("structure") || response.headers.get("X-Reflux-Hash") || fromUrl,
        pageHash: response.headers.get("X-Reflux-Page-Hash") || fromUrl,
      };
    } catch {
      return null;
    }
  }

  // 混合模式的页内导航：先向页面入口取缓存结构里的页面半段（只有 set routes，没有 create shell），
  // 挂到现有壳上；再把同一份完整结构哈希带给服务端 `reflux:nav`，让实时通道只补种子（静态页则
  // 一次绘制都不必做）。取不到缓存就回退到实时绘制。
  async function navigate(data) {
    if (!ui) return;
    const seq = ++navSeq;
    const gen = ++fragmentGen;
    const page = await loadPage(data.path || "/", location.search);
    if (seq !== navSeq) return;
    const payload = { ...data };
    if (page) {
      hash = page.hash || null;
      if (page.pageHash) payload.snapshot = page.pageHash;
      if (sink && page.bytes.length) sink(page.bytes);
      if (page.pageHash) loadFragments(data.path || "/", location.search, gen);
    } else {
      hash = null;
    }
    ui.send("reflux:nav", payload);
  }

  function connect() {
    const scheme = location.protocol === "https:" ? "wss:" : "ws:";
    socket = new WebSocket(`${scheme}//${location.host}${BOOT.path}?codec=${BOOT.codec}`);
    socket.addEventListener("open", () => {
      ready = true;
      retry = 500;
      while (backlog.length) socket.send(backlog.shift());
      const data = where();
      if (hash) data.snapshot = hash;
      ui.send("reflux:hello", data);
    });
    socket.addEventListener("message", (event) => {
      if (!sink) return;
      if (typeof event.data === "string") sink(new TextEncoder().encode(event.data));
      else if (event.data instanceof ArrayBuffer) sink(new Uint8Array(event.data));
      else if (event.data instanceof Blob) event.data.arrayBuffer().then((buf) => sink(new Uint8Array(buf)));
    });
    socket.addEventListener("close", () => {
      ready = false;
      if (retryTimer !== null) return;
      retryTimer = setTimeout(() => {
        retryTimer = null;
        connect();
      }, retry);
      retry = Math.min(retry * 2, 10000);
    });
    socket.addEventListener("error", () => {});
  }

  function begin() {
    if (!sink || !ui || started) return;
    started = true;
    loadFrame().then((frame) => {
      if (frame) {
        hash = frame.hash;
        sink(frame.bytes);
        loadFragments(toApp(location.pathname), location.search, ++fragmentGen);
      }
      connect();
    });
  }

  return {
    subscribe(push) {
      sink = push;
      loadFrame();
      begin();
    },
    attach(handle) {
      ui = handle;
      begin();
    },
    navigate(data) {
      return navigate(data);
    },
    emit(bytes) {
      const data = new Uint8Array(bytes);
      if (ready && socket && socket.readyState === WebSocket.OPEN) socket.send(data);
      else backlog.push(data);
    },
    close() {
      if (socket) socket.close();
    },
  };
}

// 静态模式：没有 socket。首帧取缓存结构帧，上行逐条 POST（响应是一帧动作列表），
// 页面导航由浏览器整页加载（`start()` 在静态模式下不装 SPA 导航监听）。
function staticTransport(config) {
  let sink = null;
  let frameLoad = null;
  let fragmentGen = 0;
  let chain = Promise.resolve();
  const frameUrl = base + config.entry + toApp(location.pathname) + location.search;
  const uplinkUrl = base + config.uplink + toApp(location.pathname) + location.search;

  async function loadFragments(path, search, gen) {
    if (!config.manifest || !config.fragment) return;
    try {
      const response = await fetch(base + config.manifest + path + search);
      if (!response.ok) return;
      const body = await response.json();
      const fragments = Array.isArray(body && body.fragments) ? body.fragments : [];
      await Promise.all(
        fragments.map(async (item) => {
          if (!item || typeof item.entry !== "string") return;
          try {
            const reply = await fetch(base + item.entry);
            if (!reply.ok) return;
            const bytes = new Uint8Array(await reply.arrayBuffer());
            if (gen !== fragmentGen) return;
            if (sink && bytes.length) sink(bytes);
          } catch {
            /* 片段拉取失败：占位保持原样 */
          }
        })
      );
    } catch {
      /* 没有清单：页面照常工作 */
    }
  }

  function loadFrame() {
    if (frameLoad) return frameLoad;
    frameLoad = fetch(frameUrl)
      .then(async (response) => {
        if (!response.ok) return null;
        const bytes = new Uint8Array(await response.arrayBuffer());
        const fromUrl = (response.url.match(/\/([A-Za-z0-9_-]{22})\.(?:acc|json)(?:$|[?#])/) || [])[1] || null;
        return { bytes, hash: response.headers.get("X-Reflux-Hash") || fromUrl };
      })
      .catch(() => null);
    return frameLoad;
  }

  return {
    subscribe(push) {
      sink = push;
      loadFrame().then((frame) => {
        if (frame) {
          sink(frame.bytes);
          loadFragments(toApp(location.pathname), location.search, ++fragmentGen);
        }
      });
    },
    emit(bytes) {
      const body = new Uint8Array(bytes);
      chain = chain
        .then(() =>
          fetch(uplinkUrl, {
            method: "POST",
            headers: {
              "Content-Type": body[0] === 1 ? "application/octet-stream" : "application/json",
            },
            body,
          })
        )
        .then(async (response) => (response.ok ? new Uint8Array(await response.arrayBuffer()) : null))
        .then((answer) => {
          if (answer && answer.length > 2 && sink) sink(answer);
        })
        .catch(() => {});
    },
    close() {},
  };
}

/**
 * How this host mounts the renderer. The codec is the host's word — `acc`, fluxen's schema-driven
 * binary wire (fluxen ADR 0080), with `json` left as the readable debug form — and so is the path.
 * Neither belongs to the renderer, and neither belongs in a page's markup: a page that mounts
 * reflux asks this module for them (ADR 0046 put the same split inside fluxen: the boot decides
 * nothing about the address).
 */
export const BOOT = {
  codec: "acc",
  path: "/ws",
};

// 实时（dynamic）模式的传输：socket 由宿主自己的 runtime 拥有（fluxen 自 v0.7.13 起不再内置 socket）。
// 每次连接打开都重新说一次 hello——重连是另一次握手，服务端那时不认识旧的 socket。
function socketTransport() {
  let sink = null;
  let ui = null;
  let socket = null;
  let ready = false;
  let helloed = false;
  let retry = 500;
  let retryTimer = null;
  const backlog = [];

  function sayHello() {
    if (!ready || !ui || helloed) return;
    helloed = true;
    ui.send("reflux:hello", where());
  }

  function connect() {
    const scheme = location.protocol === "https:" ? "wss:" : "ws:";
    socket = new WebSocket(`${scheme}//${location.host}${BOOT.path}?codec=${BOOT.codec}`);
    socket.binaryType = "arraybuffer";
    socket.addEventListener("open", () => {
      ready = true;
      helloed = false;
      retry = 500;
      while (backlog.length) socket.send(backlog.shift());
      sayHello();
    });
    socket.addEventListener("message", (event) => {
      if (!sink) return;
      if (typeof event.data === "string") sink(new TextEncoder().encode(event.data));
      else if (event.data instanceof ArrayBuffer) sink(new Uint8Array(event.data));
      else if (event.data instanceof Blob) event.data.arrayBuffer().then((buf) => sink(new Uint8Array(buf)));
    });
    socket.addEventListener("close", () => {
      ready = false;
      helloed = false;
      if (retryTimer !== null) return;
      retryTimer = setTimeout(() => {
        retryTimer = null;
        connect();
      }, retry);
      retry = Math.min(retry * 2, 10000);
    });
    socket.addEventListener("error", () => {});
  }

  return {
    subscribe(push) {
      sink = push;
      connect();
    },
    emit(bytes) {
      const data = new Uint8Array(bytes);
      if (ready && socket && socket.readyState === WebSocket.OPEN) socket.send(data);
      else if (backlog.length < 256) backlog.push(data);
    },
    attach(handle) {
      ui = handle;
      sayHello();
    },
    close() {
      if (socket) socket.close();
    },
  };
}

let socketLink = null;

// An upload field's bytes go to the app's upload seam (fluxen ADR 0074): one multipart POST, with
// progress and abort, resolving to the JSON value that becomes the record's `value`. The page only
// gets this hook when the server declared the seam, so an app without one keeps the field disabled
// the way Fluxen's contract asks.
function uploadAdapter(url) {
  return (file, call = {}) =>
    new Promise((resolve, reject) => {
      if (call.signal && call.signal.aborted) {
        reject(new Error("upload aborted"));
        return;
      }
      const xhr = new XMLHttpRequest();
      xhr.open("POST", url, true);
      const token = remembered();
      if (token) xhr.setRequestHeader("X-Reflux-Token", token);
      if (call.signal) {
        call.signal.addEventListener("abort", () => xhr.abort(), { once: true });
      }
      if (call.onProgress && xhr.upload) {
        xhr.upload.onprogress = (event) => {
          call.onProgress(event.loaded, event.lengthComputable ? event.total : 0);
        };
      }
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          const text = xhr.responseText || "";
          let value = null;
          if (text) {
            try {
              value = JSON.parse(text);
            } catch {
              value = text;
            }
          }
          resolve(value);
        } else {
          const tail = (xhr.responseText || "").slice(0, 200);
          reject(new Error(`upload failed: HTTP ${xhr.status}${tail ? " " + tail : ""}`));
        }
      };
      xhr.onerror = () => reject(new Error("upload failed: network error"));
      xhr.onabort = () => reject(new Error("upload aborted"));
      const form = new FormData();
      if (call.id) form.append("id", call.id);
      form.append("file", file, file.name);
      xhr.send(form);
    });
}

// A direct upload's bytes go straight from the page to object storage; reflux only signs the trip.
// The sign endpoint answers `{url, method?, headers?, key?}`: the browser PUTs (or POSTs) the raw
// file to `url` and, when `key` is present, the field's record `value` is `{key}` (else the object
// store's response body, JSON-parsed when possible).
function signedUploadAdapter(signUrl) {
  return (file, call = {}) =>
    new Promise((resolve, reject) => {
      if (call.signal && call.signal.aborted) {
        reject(new Error("upload aborted"));
        return;
      }
      const ask = new XMLHttpRequest();
      const xhr = new XMLHttpRequest();
      const fail = (status, text) => {
        const tail = (text || "").slice(0, 200);
        reject(new Error(`upload failed: HTTP ${status}${tail ? " " + tail : ""}`));
      };
      const abort = () => {
        ask.abort();
        xhr.abort();
      };
      if (call.signal) call.signal.addEventListener("abort", abort, { once: true });
      ask.open("POST", signUrl, true);
      ask.setRequestHeader("Content-Type", "application/json");
      const token = remembered();
      if (token) ask.setRequestHeader("X-Reflux-Token", token);
      ask.onload = () => {
        if (ask.status < 200 || ask.status >= 300) {
          fail(ask.status, ask.responseText);
          return;
        }
        if (call.signal && call.signal.aborted) {
          reject(new Error("upload aborted"));
          return;
        }
        let issued;
        try {
          issued = JSON.parse(ask.responseText || "{}");
        } catch (e) {
          reject(new Error(`sign reply is not JSON: ${e}`));
          return;
        }
        if (!issued || typeof issued.url !== "string" || !issued.url) {
          reject(new Error("sign reply has no url"));
          return;
        }
        const headers = { ...(issued.headers || {}) };
        const lowered = Object.keys(headers).map((name) => name.toLowerCase());
        if (file.type && !lowered.includes("content-type")) headers["Content-Type"] = file.type;
        xhr.open(issued.method || "PUT", issued.url, true);
        for (const [name, value] of Object.entries(headers)) xhr.setRequestHeader(name, value);
        if (issued.credentials === true) xhr.withCredentials = true;
        if (call.onProgress && xhr.upload) {
          xhr.upload.onprogress = (event) => {
            call.onProgress(event.loaded, event.lengthComputable ? event.total : 0);
          };
        }
        xhr.onload = () => {
          if (xhr.status < 200 || xhr.status >= 300) {
            fail(xhr.status, xhr.responseText);
            return;
          }
          if (issued.key !== undefined) {
            resolve({ key: issued.key });
            return;
          }
          const text = xhr.responseText || "";
          if (!text) {
            resolve(null);
            return;
          }
          try {
            resolve(JSON.parse(text));
          } catch {
            resolve(text);
          }
        };
        xhr.onerror = () => reject(new Error("upload failed: network error"));
        xhr.onabort = () => reject(new Error("upload aborted"));
        xhr.send(file);
      };
      ask.onerror = () => reject(new Error("upload failed: network error"));
      ask.onabort = () => reject(new Error("upload aborted"));
      ask.send(
        JSON.stringify({
          ...(call.id ? { id: call.id } : {}),
          name: file.name,
          size: file.size,
          type: file.type,
        }),
      );
    });
}

/** The boot options for `mount()`: read the host's config once, then decide the upload hook. */
export async function bootOptions() {
  const boot = { codec: BOOT.codec, hooks: {} };
  try {
    const response = await fetch(base + "/_reflux/boot", { cache: "no-store" });
    if (response.ok) {
      const config = await response.json();
      if (config && config.upload) {
        if (config.upload.sign) {
          boot.hooks.upload = signedUploadAdapter(config.upload.sign);
        } else if (config.upload.url) {
          boot.hooks.upload = uploadAdapter(config.upload.url);
        }
      }
      if (config && config.snapshot && config.snapshot.entry) {
        if (config.snapshot.mode === "static" && config.snapshot.uplink) {
          snapshotStatic = staticTransport(config.snapshot);
          boot.transport = snapshotStatic;
        } else {
          hybridTransport = snapshotTransport(config.snapshot);
          boot.transport = hybridTransport;
        }
      }
    }
  } catch {
    /* no boot config reachable (a bare static server): mount without the upload hook */
  }
  if (!boot.transport) {
    socketLink = socketTransport();
    boot.transport = socketLink;
  }
  return boot;
}

// 复制是浏览器的事实。`.reflux-copy` 是触发按钮；它最近的 `.reflux-copy-scope` 是消息行，
// 文本取作用域里的 `.reflux-copy-text`（答案文本），没有再退回作用域本身。不经过 socket：
// 剪贴板不属于服务端状态。data-copied 只给样式一个短暂的回执，不算协议字段。
const COPY_TRIGGER = ".reflux-copy";
const COPY_SCOPE = ".reflux-copy-scope";
const COPY_TEXT = ".reflux-copy-text";

function copyText(text) {
  if (window.isSecureContext && navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    return navigator.clipboard.writeText(text);
  }
  return new Promise((resolve, reject) => {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "0";
    area.style.left = "0";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    area.remove();
    if (ok) resolve();
    else reject(new Error("copy failed"));
  });
}

function installCopy() {
  document.addEventListener("click", (event) => {
    const trigger = event.target instanceof Element ? event.target.closest(COPY_TRIGGER) : null;
    if (!trigger) return;
    const scope = trigger.closest(COPY_SCOPE);
    if (!scope) return;
    const source = scope.querySelector(COPY_TEXT) || scope;
    const text = (source.innerText || source.textContent || "").trim();
    if (!text) return;
    copyText(text)
      .then(() => {
        trigger.setAttribute("data-copied", "1");
        setTimeout(() => trigger.removeAttribute("data-copied"), 1200);
      })
      .catch(() => {});
  });
}

export function start(ui) {
  if (!ui || typeof ui.send !== "function") {
    throw new Error("reflux runtime: start(ui) needs the handle mount() returns");
  }
  installCopy();
  if (hybridTransport) hybridTransport.attach(ui);
  if (socketLink) socketLink.attach(ui);
  // hello 由传输在 WS open 时经这只句柄发出（每次连接一次）；混合模式走钩子传输，
  // 由 `snapshotTransport` 在 WS open 时发 hello。这里只管页面自己的事。
  // 静态模式没有 socket 可谈导航：链接交给浏览器整页加载，不装下面的两个监听。
  if (!snapshotStatic) {
    const requestNavigation = () => {
      const data = where();
      if (hybridTransport) hybridTransport.navigate(data);
      else ui.send("reflux:nav", data);
    };
    addEventListener("popstate", () => {
      // 后退/前进：浏览器已经把地址栏换了，这里只负责把请求送上去
      requestNavigation();
    });
    // 同源应用链接走页面切换而不是整页刷新：普通点击被拦下，地址栏与页面标记同步后送上同一条
    // `reflux:nav`（与后退/前进同一条路）；带修饰键、target、download 或外链的回退给浏览器。
    document.addEventListener("click", (event) => {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
        return;
      }
      const anchor = event.target instanceof Element ? event.target.closest("a[href]") : null;
      if (!anchor || (anchor.target && anchor.target !== "_self") || anchor.hasAttribute("download")) return;
      const href = anchor.getAttribute("href") || "";
      if (!href || href.startsWith("#")) return;
      let url;
      try {
        url = new URL(href, document.baseURI);
      } catch {
        return;
      }
      if (url.origin !== location.origin) return;
      if (url.pathname === location.pathname && url.search === location.search && url.hash) return;
      event.preventDefault();
      const appPath = toApp(url.pathname);
      const next = toBrowser(appPath) + url.search + url.hash;
      if (next !== location.pathname + location.search + location.hash) history.pushState(null, "", next);
      markCurrent(appPath);
      requestNavigation();
    });
  }
  const root = region();
  new MutationObserver(schedule).observe(root, {
    childList: true,
    subtree: true,
    characterData: true, // attributes 故意不看：输入框的 class 天天在变
  });
  mirror(); // 首屏：DOM 里已有的那批标记
  paint(); // 首屏的页面选项（渲染器可能比这里先跑）
  new MutationObserver(paint).observe(region(), {
    attributes: true,
    attributeFilter: Object.keys(TOKENS).map((member) => `data-${member}`),
  });
}