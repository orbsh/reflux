"""Put the page tree inside the wheel, with a renderer bundle already in it.

`pip install reflux` has to give a server that serves pages: the page tree, the framework's own
runtime (`reflux.js`, `reflux.css`), and the renderer's js + wasm. The last part is a build product of
another repository (~3 MB of hashed names) and is not in git at all, so it is fetched **here**,
while the wheel is being built, and copied in with everything else:

    www/                      →  reflux/www/                      (the wheel)
    www/static/vendor/fluxen/ →  reflux/www/static/vendor/fluxen/  (fetched, never committed)

The repository keeps its `www/` at the root; the package-internal copy exists only inside a built
wheel, which is why `reflux/app.py` looks for `reflux/www` first and falls back to the root (a checkout,
and an editable install, see the root).

No pin, no fixed revision: reflux follows the renderer's newest release (2026-11-25), so the bundle a
wheel carries is whatever was newest when it was built — `versions.json` inside records which one that
was. No network when it is not needed: a bundle already installed (manifest present, every file it
lists on disk) is reused, so a local `uv build` after one `tools/vendor.py fetch` is offline. A build
that does have to fetch fails loudly rather than shipping a server with no pages.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

ROOT = pathlib.Path(__file__).resolve().parent
PAGES = ROOT / "www"
BUNDLE = PAGES / "static" / "vendor" / "fluxen"


# Where a Linux puts its trust store. Only tried when the build interpreter has none of its own.
CA_CANDIDATES = (
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/ssl/certs/ca-bundle.crt",
    "/etc/pki/tls/certs/ca-bundle.crt",
)


def ensure_ca_bundle() -> None:
    """Point urllib at a CA bundle when the build interpreter's own default is missing.

    A build backend runs under an interpreter we did not choose. A uv-managed one can be compiled with
    an openssl default path that does not exist on the machine building the wheel (NixOS keeps its own
    in the store), and then every https fetch fails with CERTIFICATE_VERIFY_FAILED — a fact about the
    builder, not about the release. `SSL_CERT_FILE` is the knob urllib obeys.
    """
    current = os.environ.get("SSL_CERT_FILE")
    if current and pathlib.Path(current).is_file():
        return
    for candidate in CA_CANDIDATES:
        if pathlib.Path(candidate).is_file():
            os.environ["SSL_CERT_FILE"] = candidate
            return


class VendorHook(BuildHookInterface):
    """Make sure a renderer bundle is installed, then hand every file of `www/` to the wheel."""

    PLUGIN_NAME = "vendor"

    def initialize(self, version: str, build_data: dict) -> None:
        if self.target_name != "wheel":
            return  # an sdist carries the fetch script; the wheel is what needs pages
        self._ensure_bundle()
        self._ensure_acc()
        for path in sorted(PAGES.rglob("*")):
            if not path.is_file() or not self._ship(path):
                continue
            build_data["force_include"][str(path)] = f"reflux/www/{path.relative_to(PAGES)}"

    def _ensure_acc(self) -> None:
        """Compile the PyO3 wire codec (`bindings/acc-py`) into the wheel's `reflux/_acc.*`.

        The extension is a build product of this checkout (Rust + fluxen's acc/content crates),
        not tracked source, so a wheel build has to produce it; a healthy build product is reused
        offline. `tools/build_acc.py --check` decides staleness.
        """
        check = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "build_acc.py"), "--check"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        if check.returncode == 0:
            return
        print("vendor: building the acc PyO3 extension for the wheel", file=sys.stderr)
        subprocess.run([sys.executable, str(ROOT / "tools" / "build_acc.py")], check=True, cwd=str(ROOT))
        extension = "_acc.pyd" if os.name == "nt" else "_acc.so"
        if not (ROOT / "reflux" / extension).is_file():
            raise SystemExit(f"vendor: build_acc.py left no reflux/{extension}")

    def _ship(self, path: pathlib.Path) -> bool:
        """Only the renderer goes in with the vendored tree.

        `www/static/vendor/` also collects what an example needs — the charts module looks for
        `vendor/g2chart` — and those are the example's business, not a server's that never asks for
        a chart. The renderer is the one bundle a page cannot load without.
        """
        parts = path.relative_to(PAGES).parts
        if parts[:3] != ("static", "vendor", "fluxen") and parts[:2] == ("static", "vendor"):
            return False
        return True

    def _ensure_bundle(self) -> None:
        """Whatever is installed is kept; otherwise the newest release is fetched.

        "Installed" means the manifest is there and every file it lists is on disk — the same thing
        the gates check. There is no revision to compare against, because there is no pin: a wheel
        built today may carry a newer renderer than one built yesterday, and `versions.json` inside
        each wheel says which one it got.
        """
        if self._bundle_complete():
            return
        print("vendor: fetching the newest renderer release into the wheel", file=sys.stderr)
        ensure_ca_bundle()
        subprocess.run(
            [sys.executable, str(ROOT / "tools" / "vendor.py"), "fetch"],
            check=True,
            cwd=str(ROOT),
        )
        if not self._bundle_complete():
            raise SystemExit("vendor: fetch left no complete bundle in www/static/vendor/fluxen")

    @staticmethod
    def _bundle_complete() -> bool:
        manifest = BUNDLE / "versions.json"
        try:
            listed = json.loads(manifest.read_text(encoding="utf-8"))["files"]
        except (OSError, ValueError, KeyError):
            return False
        # `listed` keys are prefixed with `vendor/fluxen/`, i.e. relative to `www/static/`.
        return all((PAGES / "static" / name).is_file() for name in listed)
