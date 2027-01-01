#!/usr/bin/env python3
"""
Phase B Generator 2: rust-backend gaps (Sakae Max flagship vertical).
Every generated Rust 2024 block is compiled & linted with real `cargo clippy -p native_check -- -D warnings`
against Jan 1, 2027 live crates (`axum 0.8.9`, `tokio 1.55.1`, `sqlx 0.9.1`, `tonic 0.14.11`,
`reqwest 0.13.6`, `argon2 0.6.0`, `jsonwebtoken 12.0.0`, `garde 0.23.0`, `secrecy 0.10.3`,
`dashmap 6.2.1`, `jiff 1.2.0`, `redis 1.8.6`, `opentelemetry 0.33.1`, `tower-http 0.7.1`).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_core import BANK, load_done_keys, load_firewall, synthesize_verified_record

SYSTEM_PROMPT = """You are a principal Rust 2024 systems engineer writing production backend code (Jan 1, 2027 crate ecosystem).

Hard rules (fail-closed verified by `rustfmt --edition 2024` AND real `cargo clippy -- -D warnings` against installed Jan 1, 2027 crates):
- Rust Edition 2024 ONLY.
- Use `jiff` (1.2.0) for all timestamps/durations. NEVER use `chrono::`.
- Use ONLY these installed crates with their exact Jan 1, 2027 APIs:
  `axum` 0.8.9, `tokio` 1.55.1, `sqlx` 0.9.1, `tonic` 0.14.11, `prost` 0.14.6, `reqwest` 0.13.6,
  `argon2` 0.6.0, `jsonwebtoken` 12.0.0, `garde` 0.23.0, `secrecy` 0.10.3, `dashmap` 6.2.1,
  `jiff` 1.2.0, `redis` 1.8.6, `tower` 0.5.3, `tower_http` 0.7.1, `tracing` 0.1.45,
  `tracing_subscriber` 0.3.24, `opentelemetry` 0.33.1, `serde` 1.0.230, `serde_json` 1.0.158,
  `thiserror` 2.0.31, `anyhow` 1.0.106, `uuid` 1.30.1, `bytes` 1.12.2, `futures` 0.3.34, `parking_lot` 0.13.0.
- Put ALL code in a single self-contained ```rust block that compiles cleanly as a library crate (`lib.rs`) with zero warnings under `cargo clippy -- -D warnings` (avoid unused imports, dead code, or `unwrap()` in production paths)."""

CRATE_SPECS = [
    (
        "axum_jiff_dashmap_ratelimit",
        "dashmap::",
        "Write a production Rust 2024 `axum` 0.8.9 + `dashmap` 6.2.1 + `jiff` 1.2.0 sliding-window rate limiter state and Axum handler (`pub fn build_router`) returning HTTP 429 with `Retry-After` when a tenant exceeds its per-minute quota. Must compile cleanly under `cargo clippy -- -D warnings`.",
    ),
    (
        "garde_secrecy_axum_signup",
        "garde::",
        "Write a production Rust 2024 user registration payload validated with `garde` 0.23.0 (`#[derive(Validate)]`) and password handling wrapped in `secrecy::SecretString` 0.10.3 (`ExposeSecret`), exposed via an `axum` 0.8.9 JSON handler with structured `thiserror` error mapping. Must compile cleanly under `cargo clippy -- -D warnings`.",
    ),
    (
        "jsonwebtoken_v12_auth",
        "jsonwebtoken::",
        "Write a production Rust 2024 JWT issuer and verifier module using `jsonwebtoken` 12.0.0 (`Header`, `EncodingKey`, `DecodingKey`, `Validation`, `encode`, `decode`), `jiff::Timestamp` for `iat`/`exp`, and `secrecy::SecretString` for the signing key. Must compile cleanly under `cargo clippy -- -D warnings`.",
    ),
    (
        "reqwest_013_resilient_client",
        "reqwest::",
        "Write a production Rust 2024 HTTP webhook dispatcher using `reqwest` 0.13.6 (`Client::builder()`), `jiff::Timestamp`, exponential backoff via `tokio::time::sleep`, and `thiserror` error taxonomy. Must compile cleanly under `cargo clippy -- -D warnings`.",
    ),
    (
        "redis_185_cache_helper",
        "redis::",
        "Write a production Rust 2024 async Redis cache-aside helper using `redis` 1.8.6 (`redis::Client`, `redis::AsyncCommands`) with `serde` JSON serialization and explicit TTL seconds. Must compile cleanly under `cargo clippy -- -D warnings`.",
    ),
    (
        "tracing_otel_metrics",
        "opentelemetry::",
        "Write a production Rust 2024 instrumentation helper using `tracing` 0.1.45 (`#[tracing::instrument]`) and `opentelemetry` 0.33.1 (`KeyValue`, `global::meter`) recording request latency histograms and error counters. Must compile cleanly under `cargo clippy -- -D warnings`.",
    ),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="nemotron-cascade-3-30b-a3b-mlx-8bit")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-retries", type=int, default=3)
    ap.add_argument("--out", default=str(BANK / "inbox/phase_b_rust_backend/records.jsonl"))
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    firewall = load_firewall()
    done = load_done_keys(out_path)

    tasks = [(f"rust_backend_{tag}", req_sub, prompt) for tag, req_sub, prompt in CRATE_SPECS if f"rust_backend_{tag}" not in done]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    ok_cnt = 0
    fail_cnt = 0
    with out_path.open("a", encoding="utf-8") as fh:
        for pk, req_sub, prompt in tasks:
            rec, errs = synthesize_verified_record(
                prompt_key=pk,
                domain="rust-backend",
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt,
                required_substrings=[req_sub],
                require_block_types=["rust"],
                endpoint=args.endpoint,
                model=args.model,
                firewall=firewall,
                max_retries=args.max_retries,
                rust_target="native",
                cargo_check=True,
                clippy=True,
            )
            if rec:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                ok_cnt += 1
                print(f"[PASS] {pk} (attempts={rec['generator_meta']['attempts']})", flush=True)
            else:
                fail_cnt += 1
                print(f"[FAIL] {pk}: {errs[:3]}", flush=True)

    print(json.dumps({"generator": "gen_rust_backend_gaps", "passed": ok_cnt, "failed": fail_cnt, "out": str(out_path)}))


if __name__ == "__main__":
    main()
