#!/usr/bin/env python3
"""
Phase B Generator 3: rust-fullstack-wasm gaps (Sakae Max flagship vertical).
Every generated Rust 2024 WASM block is compiled with real
`cargo check -p wasm_check --target wasm32-unknown-unknown` against Jan 1, 2027 crates
(`wasm-bindgen 0.2.132`, `wasm-bindgen-futures 0.4.82`, `web-sys 0.3.109`, `js-sys 0.3.109`,
`gloo 0.13.0`, `serde-wasm-bindgen 0.6.5`, `console_error_panic_hook 0.1.7`).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_core import BANK, load_done_keys, load_firewall, synthesize_verified_record

SYSTEM_PROMPT = """You are a principal Rust 2024 WebAssembly engineer building browser-native WASM modules (Jan 1, 2027 crate ecosystem).

Hard rules (fail-closed verified by `rustfmt --edition 2024` AND real `cargo check --target wasm32-unknown-unknown`):
- Rust Edition 2024 ONLY.
- Use ONLY these installed crates: `wasm_bindgen` 0.2.132, `wasm_bindgen_futures` 0.4.82, `web_sys` 0.3.109 (features: Window, Document, Element, HtmlElement, HtmlCanvasElement, CanvasRenderingContext2d, WebGl2RenderingContext, Performance, Navigator, Storage, Event, EventTarget, MouseEvent, PointerEvent, KeyboardEvent, console), `js_sys` 0.3.109, `gloo` 0.13.0, `serde` 1.0.230, `serde_json` 1.0.158, `serde_wasm_bindgen` 0.6.5, `console_error_panic_hook` 0.1.7.
- NEVER use `chrono::`.
- Put ALL Rust code in a single self-contained ```rust block that compiles cleanly as `lib.rs` under `--target wasm32-unknown-unknown`, with explicit resource cleanup (`Drop` or `.free()` where applicable)."""

WASM_SPECS = [
    (
        "gloo_storage_timers",
        "gloo::",
        "Write a Rust 2024 WASM module using `gloo::storage::{LocalStorage, Storage}` (0.13.0) and `wasm_bindgen` (0.2.132) to persist and retrieve a typed `WorkspacePrefs` struct via `serde`, returning clean `Result<JsValue, JsValue>` errors to JS. Must compile under `--target wasm32-unknown-unknown`.",
    ),
    (
        "gloo_events_canvas_pointer",
        "gloo::",
        "Write a Rust 2024 WASM struct `CanvasPointerTracker` using `gloo::events::EventListener` (0.13.0), `web_sys::HtmlCanvasElement`, and `wasm_bindgen` that attaches a `pointermove` listener to a canvas element, tracks normalized coordinates, and automatically detaches when dropped (`Drop`). Must compile under `--target wasm32-unknown-unknown`.",
    ),
    (
        "serde_wasm_bindgen_metrics",
        "serde_wasm_bindgen::",
        "Write a Rust 2024 WASM telemetry aggregator using `wasm_bindgen`, `serde`, and `serde_wasm_bindgen` (0.6.5) that accepts a JS array of latency samples (`JsValue`), computes p50/p95/p99 percentiles in Rust, and returns a typed JS object with zero panics. Must compile under `--target wasm32-unknown-unknown`.",
    ),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="nemotron-cascade-3-30b-a3b-mlx-8bit")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-retries", type=int, default=3)
    ap.add_argument("--out", default=str(BANK / "inbox/phase_b_rust_wasm/records.jsonl"))
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    firewall = load_firewall()
    done = load_done_keys(out_path)

    tasks = [(f"rust_wasm_{tag}", req_sub, prompt) for tag, req_sub, prompt in WASM_SPECS if f"rust_wasm_{tag}" not in done]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    ok_cnt = 0
    fail_cnt = 0
    with out_path.open("a", encoding="utf-8") as fh:
        for pk, req_sub, prompt in tasks:
            rec, errs = synthesize_verified_record(
                prompt_key=pk,
                domain="rust-fullstack-wasm",
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt,
                required_substrings=[req_sub],
                require_block_types=["rust"],
                endpoint=args.endpoint,
                model=args.model,
                firewall=firewall,
                max_retries=args.max_retries,
                rust_target="wasm32",
                cargo_check=True,
                clippy=False,
            )
            if rec:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                ok_cnt += 1
                print(f"[PASS] {pk} (attempts={rec['generator_meta']['attempts']})", flush=True)
            else:
                fail_cnt += 1
                print(f"[FAIL] {pk}: {errs[:3]}", flush=True)

    print(json.dumps({"generator": "gen_rust_wasm_fullstack", "passed": ok_cnt, "failed": fail_cnt, "out": str(out_path)}))


if __name__ == "__main__":
    main()
