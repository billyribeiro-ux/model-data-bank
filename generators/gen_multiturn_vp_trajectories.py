#!/usr/bin/env python3
"""
Phase B Generator 7: multiturn-agent-tools trajectories (Jan 1, 2027).
Replaces the 861 quarantined `svelte-check` trajectories with clean multi-turn tool-call loops
using `vp check`, `vp lint --deny-warnings`, `vp test run`, `vp build`, `cargo clippy -- -D warnings`,
`cargo check --target wasm32-unknown-unknown`, and `pnpm exec playwright test`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_core import BANK, call_teacher, check_bans, check_firewall, extract_fences, load_done_keys, load_firewall, norm, verify_blocks

SYSTEM_PROMPT = """You are generating a verified multi-turn agentic coding trajectory in JSON format (Jan 1, 2027 stack).
Return ONLY a valid JSON object with key `"messages"` containing a realistic multi-turn trajectory:
- Turn 1: `user` bug report or feature request
- Turn 2: `assistant` with `reasoning_content` + `tool_calls` (using `forge_acp_v2` tools: `find_files`, `read_file`, `run_command`) to reproduce BEFORE editing
- Turn 3: `tool` realistic command/file observation
- Turn 4: `assistant` with `reasoning_content` + `tool_calls` (`write_file` / `edit_file`) applying the fix
- Turn 5: `tool` write result
- Turn 6: `assistant` running real verification (`vp check`, `pnpm exec tsc --noEmit`, `vp test run`, `cargo clippy -- -D warnings`, or `pnpm exec playwright test` — NEVER `svelte-check`, NEVER `npm`/`npx`/`yarn`/`bun`, NEVER `chrono::`)
- Turn 7: `tool` clean green verification output
- Turn 8: `assistant` concise final summary citing the verified command results.

All `.svelte`, `.ts`, and `.rs` code inside `write_file` tool_calls will be compiled by real svelte@5.64.0 / tsc@7.1.2 / oxlint@1.100.0 / rustfmt 2024."""

TRAJECTORY_SPECS = [
    (
        "vp_check_svelte5_rune_fix",
        "A Svelte 5.64.0 component `src/routes/billing/+page.svelte` has a stale Svelte 4 `export let` and `$:` reactive block failing `vp check`. Generate a complete repro -> fix -> `vp check && pnpm exec tsc --noEmit` verification trajectory.",
    ),
    (
        "rust_jiff_clippy_fix",
        "A Rust 2024 Axum handler `src/handlers/session.rs` uses deprecated `chrono::Utc::now()` and fails `cargo clippy -- -D warnings`. Generate a complete repro -> migrate to `jiff::Timestamp` -> `cargo clippy -- -D warnings` verification trajectory.",
    ),
    (
        "wasm32_gloo_drop_fix",
        "A Rust 2024 WASM module `src/canvas.rs` leaks a `pointermove` event listener on unmount. Generate a complete repro -> fix with `gloo::events::EventListener` + `Drop` -> `cargo check --target wasm32-unknown-unknown` verification trajectory.",
    ),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="nemotron-cascade-3-30b-a3b-mlx-8bit")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=str(BANK / "inbox/phase_b_multiturn_vp/records.jsonl"))
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    firewall = load_firewall()
    done = load_done_keys(out_path)

    tasks = [(f"mt_vp_{tag}", prompt) for tag, prompt in TRAJECTORY_SPECS if f"mt_vp_{tag}" not in done]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    ok_cnt = fail_cnt = 0
    with out_path.open("a", encoding="utf-8") as fh:
        for pk, prompt in tasks:
            if check_firewall(prompt, firewall):
                fail_cnt += 1
                continue
            try:
                _, raw = call_teacher(
                    args.endpoint,
                    args.model,
                    [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
                    temperature=0.5,
                    max_tokens=4096,
                )
                # Extract JSON block if fenced
                m = raw.find("{")
                e = raw.rfind("}")
                obj = json.loads(raw[m : e + 1])
                msgs = obj["messages"]
                assert isinstance(msgs, list) and len(msgs) >= 4
                # Verify all assistant content, tool_calls, and code blocks
                sv_b, ts_b, rs_b = [], [], []
                asst_blobs, rc_blobs = [], []
                for msg in msgs:
                    if msg.get("role") == "assistant":
                        asst_blobs.append(str(msg.get("content") or ""))
                        rc_blobs.append(str(msg.get("reasoning_content") or ""))
                        for tc in msg.get("tool_calls") or []:
                            asst_blobs.append(json.dumps(tc, ensure_ascii=False))
                            fn = tc.get("function", {})
                            if fn.get("name") in ("write_file", "create_file"):
                                a = fn.get("arguments", {})
                                if isinstance(a, str):
                                    a = json.loads(a)
                                fp = str(a.get("file_path") or a.get("path") or "")
                                c = str(a.get("content") or "")
                                if fp.endswith(".svelte"):
                                    sv_b.append(c)
                                elif fp.endswith(".ts"):
                                    ts_b.append(c)
                                elif fp.endswith(".rs"):
                                    rs_b.append(c)
                errs = check_bans("\n".join(asst_blobs), "\n".join(rc_blobs), sv_b)
                if not errs:
                    blocks = {"svelte": sv_b, "ts": ts_b, "rust": rs_b, "dockerfiles": [], "caddyfiles": [], "sql_blocks": [], "redis_blocks": []}
                    errs.extend(verify_blocks(pk, blocks, strict_tsc=False, deny_oxlint_warnings=False, cargo_check=False))
                if not errs:
                    rec_id = hashlib.sha256(norm(json.dumps(msgs, ensure_ascii=False)).encode("utf-8")).hexdigest()
                    rec = {"record_id": rec_id, "prompt_key": pk, "revision": 1, "domain": "multiturn-agent-tools", "messages": msgs}
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
                    ok_cnt += 1
                    print(f"[PASS] {pk}", flush=True)
                else:
                    fail_cnt += 1
                    print(f"[FAIL] {pk}: {errs[:3]}", flush=True)
            except Exception as exc:
                fail_cnt += 1
                print(f"[FAIL] {pk}: {exc}", flush=True)

    print(json.dumps({"generator": "gen_multiturn_vp_trajectories", "passed": ok_cnt, "failed": fail_cnt, "out": str(out_path)}))


if __name__ == "__main__":
    main()
