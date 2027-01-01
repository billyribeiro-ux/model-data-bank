#!/usr/bin/env python3
"""
Real Rust 2024 verifier harness (rustfmt + cargo check / clippy on native & wasm32-unknown-unknown).
Reads NDJSON from stdin:
  { "id": "...", "rust_blocks": [...], "target": "auto"|"native"|"wasm32", "cargo_check": true, "clippy": false }
Outputs NDJSON to stdout:
  { "id": "...", "ok": bool, "rust_checked": int, "cargo_checked": int, "errors": [...] }
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

WORKSPACE_DIR = Path(__file__).resolve().parent
RUST_ENV = {**os.environ, "RUSTUP_TOOLCHAIN": "1.101.0"}
NATIVE_LIB = WORKSPACE_DIR / "native_check" / "src" / "lib.rs"
WASM_LIB = WORKSPACE_DIR / "wasm_check" / "src" / "lib.rs"

WASM_MARKERS = re.compile(r"\b(?:wasm_bindgen|web_sys|js_sys|gloo|serde_wasm_bindgen)\b")
CHRONO_RE = re.compile(r"\bchrono::")

NATIVE_STUB = "pub fn harness_ready() -> bool {\n    true\n}\n"
WASM_STUB = "use wasm_bindgen::prelude::*;\n\n#[wasm_bindgen]\npub fn harness_ready() -> bool {\n    true\n}\n"


def check_rustfmt(code: str) -> str | None:
    try:
        res = subprocess.run(
            ["rustfmt", "--edition", "2024", "--emit", "stdout"],
            cwd=WORKSPACE_DIR,
            env=RUST_ENV,
            input=code,
            text=True,
            capture_output=True,
            timeout=10,
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "rustfmt_failed").strip().splitlines()
            return "rustfmt_err:" + " | ".join(err[:2])[:180]
        return None
    except Exception as exc:
        return f"rustfmt_exc:{exc}"


def check_cargo(code: str, target: str, use_clippy: bool) -> str | None:
    is_wasm = target == "wasm32" or (target == "auto" and bool(WASM_MARKERS.search(code)))
    lib_path = WASM_LIB if is_wasm else NATIVE_LIB
    stub = WASM_STUB if is_wasm else NATIVE_STUB
    pkg = "wasm_check" if is_wasm else "native_check"

    # Strip `#![...]` or wrap `fn main()` cleanly; lib.rs supports `fn main()` as a normal function too.
    cmd = ["cargo", "clippy" if use_clippy else "check", "-p", pkg, "--message-format=short"]
    if is_wasm:
        cmd.extend(["--target", "wasm32-unknown-unknown"])
    if use_clippy:
        cmd.extend(["--", "-D", "warnings"])

    try:
        lib_path.write_text(code, encoding="utf-8")
        res = subprocess.run(
            cmd,
            cwd=WORKSPACE_DIR,
            env=RUST_ENV,
            text=True,
            capture_output=True,
            timeout=60,
        )
        if res.returncode != 0:
            lines = [ln for ln in (res.stderr + "\n" + res.stdout).splitlines() if "error" in ln.lower()]
            summary = " | ".join(lines[:3]) if lines else (res.stderr or res.stdout)[:180]
            return f"cargo_{'wasm32' if is_wasm else 'native'}_err:{summary[:200]}"
        return None
    except Exception as exc:
        return f"cargo_exc:{exc}"
    finally:
        lib_path.write_text(stub, encoding="utf-8")


def main() -> None:
    cli_cargo = "--cargo-check" in sys.argv
    cli_clippy = "--clippy" in sys.argv

    for line in sys.stdin:
        if not line.strip():
            continue
        rec = json.loads(line)
        rid = str(rec["id"])
        blocks = rec.get("rust_blocks") or []
        target = rec.get("target", "auto")
        do_cargo = bool(rec.get("cargo_check", cli_cargo))
        do_clippy = bool(rec.get("clippy", cli_clippy))

        errors: list[str] = []
        cargo_checked = 0
        for idx, code in enumerate(blocks):
            if CHRONO_RE.search(code):
                errors.append(f"ban_chrono[{idx}]:chrono:: is forbidden (use jiff)")
                continue
            fmt_err = check_rustfmt(code)
            if fmt_err:
                errors.append(f"block[{idx}]:{fmt_err}")
                continue
            if do_cargo:
                cargo_checked += 1
                c_err = check_cargo(code, target, do_clippy)
                if c_err:
                    errors.append(f"block[{idx}]:{c_err}")

        out = {
            "id": rid,
            "ok": len(errors) == 0,
            "rust_checked": len(blocks),
            "cargo_checked": cargo_checked,
            "errors": errors,
        }
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
