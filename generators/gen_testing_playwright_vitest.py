#!/usr/bin/env python3
"""
Phase B Generator 6: testing-playwright-vitest gaps (Jan 1, 2027).
Covers: @playwright/test@1.66.1 + @axe-core/playwright@4.14.1 multi-viewport E2E/a11y/WebGL
and Vitest 5 (`vite-plus/test`) rune/component/contract tests.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_core import BANK, load_done_keys, load_firewall, synthesize_verified_record

SYSTEM_PROMPT = """You are a principal QA & browser-automation engineer writing Jan 1, 2027 Playwright 1.66.1 and Vitest 5 (`vite-plus/test`) test suites.

Hard rules (fail-closed verified by tsc@7.1.2 --noEmit strict and oxlint@1.100.0 --deny-warnings):
- Package manager / CLI commands: `pnpm exec playwright test`, `vp test run`. NEVER mention `npx`, `npm`, `yarn`, `bun`, or `svelte-check`.
- Vitest imports: use `vitest` or `vite-plus/test` (`describe`, `it`, `expect`, `vi`).
- Playwright imports: `@playwright/test` and `@axe-core/playwright` (`AxeBuilder`).
- Strict TypeScript: zero `: any`, zero unused variables, zero triple-slash references.
- Output clean, self-contained ```ts fenced blocks."""

SPECS = [
    (
        "playwright_axe_multiviewport",
        "@axe-core/playwright",
        "Write a Playwright 1.66.1 + `@axe-core/playwright` (`AxeBuilder`) E2E test suite in TypeScript 7.1.2 verifying zero critical WCAG 2.2 AA violations, zero console/page errors, and zero horizontal overflow across mobile (`390x844`), tablet (`768x1024`), and desktop (`1440x900`) viewports.",
    ),
    (
        "playwright_reduced_motion_webgl",
        "@playwright/test",
        "Write a Playwright 1.66.1 browser kinematics & WebGL verification test in TypeScript 7.1.2 that checks canvas bounding box coverage, zero WebGL console errors, and `emulateMedia({ reducedMotion: 'reduce' })` settled state.",
    ),
    (
        "vitest_valibot_contract",
        "valibot",
        "Write a Vitest 5 (`vitest`) contract test suite in TypeScript 7.1.2 validating a `valibot@1.6.0` API payload schema across valid inputs, boundary values, malformed payloads, and strict error-path assertions.",
    ),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="nemotron-cascade-3-30b-a3b-mlx-8bit")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-retries", type=int, default=3)
    ap.add_argument("--out", default=str(BANK / "inbox/phase_b_testing_pw_vitest/records.jsonl"))
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    firewall = load_firewall()
    done = load_done_keys(out_path)

    tasks = [(f"test_pw_{tag}", req_sub, prompt) for tag, req_sub, prompt in SPECS if f"test_pw_{tag}" not in done]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    ok_cnt = fail_cnt = 0
    with out_path.open("a", encoding="utf-8") as fh:
        for pk, req_sub, prompt in tasks:
            rec, errs = synthesize_verified_record(
                prompt_key=pk,
                domain="testing-playwright-vitest",
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt,
                required_substrings=[req_sub],
                require_block_types=["ts"],
                endpoint=args.endpoint,
                model=args.model,
                firewall=firewall,
                max_retries=args.max_retries,
                strict_tsc=True,
                deny_oxlint_warnings=True,
            )
            if rec:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                ok_cnt += 1
                print(f"[PASS] {pk} (attempts={rec['generator_meta']['attempts']})", flush=True)
            else:
                fail_cnt += 1
                print(f"[FAIL] {pk}: {errs[:3]}", flush=True)

    print(json.dumps({"generator": "gen_testing_playwright_vitest", "passed": ok_cnt, "failed": fail_cnt, "out": str(out_path)}))


if __name__ == "__main__":
    main()
