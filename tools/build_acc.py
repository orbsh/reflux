#!/usr/bin/env python3
"""Build reflux's PyO3 wire codec (`bindings/acc-py`) beside the package.

The extension is a build product of this checkout, not tracked source: `reflux/_acc.so` (or
`reflux/_acc.pyd` on Windows) is compiled from `bindings/acc-py` against the pinned `acc` crate
(github.com/orbsh/acc) and fluxen's `accrete`/`content` crates (git, branch main) and copied into
the package so `import reflux.acc` works from a checkout, an editable install and a wheel alike.
Run after pulling acc/fluxen changes:

    python3 tools/build_acc.py            # cargo build --release + copy
    python3 tools/build_acc.py --check    # fail when the extension is missing or older than sources
"""

from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import sysconfig

ROOT = pathlib.Path(__file__).resolve().parent.parent
CRATE = ROOT / "bindings" / "acc-py"
if sys.platform == "win32":
    LIB = CRATE / "target" / "release" / "reflux_acc.dll"
    OUT = ROOT / "reflux" / "_acc.pyd"
elif sys.platform == "darwin":
    LIB = CRATE / "target" / "release" / "libreflux_acc.dylib"
    OUT = ROOT / "reflux" / "_acc.so"
else:
    LIB = CRATE / "target" / "release" / "libreflux_acc.so"
    OUT = ROOT / "reflux" / "_acc.so"


def build() -> None:
    env = os.environ.copy()
    libdir = sysconfig.get_config_var("LIBDIR")
    if libdir:
        # A nix interpreter keeps libpython in the store, not on the linker's default path.
        env.setdefault("RUSTFLAGS", f"-L native={libdir}")
    subprocess.run(
        ["cargo", "build", "--release"],
        cwd=CRATE,
        env=env,
        check=True,
    )
    tmp = OUT.with_name(OUT.name + ".tmp")
    shutil.copyfile(LIB, tmp)
    try:
        os.replace(tmp, OUT)
    except PermissionError:
        # Windows keeps a loaded extension locked. Rename the old image aside so a running
        # server keeps its already-loaded copy while the next process imports the new one.
        backup = OUT.with_name(f"{OUT.stem}.old-{os.getpid()}{OUT.suffix}")
        if OUT.exists():
            os.replace(OUT, backup)
        os.replace(tmp, OUT)
    OUT.chmod(0o755)
    print(f"built {OUT.relative_to(ROOT)} ({OUT.stat().st_size} B)")


def stale() -> bool:
    if not OUT.exists():
        return True
    built = OUT.stat().st_mtime
    sources = [CRATE / "src" / "lib.rs", CRATE / "Cargo.toml", CRATE / "Cargo.lock"]
    return any(p.exists() and p.stat().st_mtime > built for p in sources)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="only report a missing/stale extension")
    args = ap.parse_args(argv[1:])
    if args.check:
        if stale():
            print(f"stale: {OUT.relative_to(ROOT)} is missing or older than {CRATE.relative_to(ROOT)}")
            return 1
        print(f"up to date: {OUT.relative_to(ROOT)}")
        return 0
    build()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
