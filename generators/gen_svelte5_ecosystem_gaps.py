#!/usr/bin/env python3
"""
Phase B Generator 4: svelte5-sveltekit & design-ui-enterprise ecosystem gaps (Jan 1, 2027).
Covers: @tanstack/svelte-table@9.3.8, @sveltejs/enhanced-img@1.0.2, runed@0.38.0,
bits-ui@2.24.5, mode-watcher@1.1.0, @iconify/svelte@5.2.5, svelte-sonner@1.2.3,
lightweight-charts@5.4.0, d3-shape@3.2.1 + d3-scale@4.0.3.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_core import BANK, load_done_keys, load_firewall, synthesize_verified_record

SYSTEM_PROMPT = """You are a principal Svelte 5.64.0 + SvelteKit 3.7.1 + TypeScript 7.1.2 frontend architect (Jan 1, 2027 stack).

Hard rules (fail-closed verified by svelte@5.64.0, tsc@7.1.2 --noEmit strict, and oxlint@1.100.0 --deny-warnings):
- Svelte 5 runes ONLY (`$state`, `$derived`, `$effect`, `$props`, `{@attach}`). NEVER use `export let`, `$:`, `on:click`, `<slot>`, `createEventDispatcher`, `svelte/store`, `$app/stores`, `$app/environment`, or `$lib/` (use `#lib/*`).
- Vanilla scoped `<style>` with `oklch()` colors, CSS custom properties, container queries, and `@starting-style`. NEVER use Tailwind or Lucide.
- Strict TypeScript: zero `: any`, zero unused variables.
- Output clean, self-contained ```svelte and/or ```ts fenced blocks."""

SPECS = [
    (
        "tanstack_table_v9",
        "design-ui-enterprise",
        "@tanstack/svelte-table",
        "Build an enterprise audit-log data grid in Svelte 5.64.0 using `@tanstack/svelte-table@9.3.8` with sortable columns, text filter `$state`, pagination, tabular numerals, and vanilla OKLCH CSS styling.",
    ),
    (
        "lightweight_charts_v5",
        "design-ui-enterprise",
        "lightweight-charts",
        "Build a live OHLC candlestick + volume telemetry chart in Svelte 5.64.0 using `lightweight-charts@5.4.0` (`createChart`, `CandlestickSeries`) inside `{@attach}` with ResizeObserver, timeframe `$state` tabs, and `chart.remove()` cleanup.",
    ),
    (
        "d3_shape_scale_radial",
        "design-ui-enterprise",
        "d3-shape",
        "Build a responsive SVG multi-series area & confidence-band chart in Svelte 5.64.0 using `d3-shape` (`area`, `line`, `curveMonotoneX`) and `d3-scale` (`scaleLinear`, `scaleUtc`) with reactive `$derived` paths and accessible keyboard tooltip.",
    ),
    (
        "bits_ui_command_dialog",
        "svelte5-sveltekit",
        "bits-ui",
        "Build an accessible enterprise command palette & confirmation dialog in Svelte 5.64.0 using `bits-ui@2.24.5` (`Dialog`) with `⌘K` keyboard shortcut, `$state` open binding, focus trap, and vanilla OKLCH `@starting-style` transitions.",
    ),
    (
        "runed_debounced_resize",
        "svelte5-sveltekit",
        "runed",
        "Build a live search + responsive container-aware toolbar in Svelte 5.64.0 using `runed@0.38.0` (`Debounced`, `ElementSize`, `PersistedState`) with zero manual `setTimeout` boilerplate and clean OKLCH styling.",
    ),
    (
        "enhanced_img_gallery",
        "svelte5-sveltekit",
        "@sveltejs/enhanced-img",
        "Build an art-directed responsive editorial gallery in Svelte 5.64.0 + SvelteKit 3.7 using `<enhanced:img>` (`@sveltejs/enhanced-img@1.0.2`), explicit `sizes` attributes, zero CLS aspect-ratio containers, and keyboard lightbox.",
    ),
    (
        "mode_watcher_sonner_iconify",
        "svelte5-sveltekit",
        "mode-watcher",
        "Build a theme-aware notification & preferences header in Svelte 5.64.0 using `mode-watcher@1.1.0` (`toggleMode`, `mode`), `svelte-sonner@1.2.3` (`toast`), and `@iconify/svelte@5.2.5` (`Icon`) with zero Lucide or Tailwind.",
    ),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="swift-qwen4-35b-a3b")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-retries", type=int, default=3)
    ap.add_argument("--out", default=str(BANK / "inbox/phase_b_svelte5_ecosystem/records.jsonl"))
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    firewall = load_firewall()
    done = load_done_keys(out_path)

    tasks = [(f"sv5_eco_{tag}", dom, req_sub, prompt) for tag, dom, req_sub, prompt in SPECS if f"sv5_eco_{tag}" not in done]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    ok_cnt = fail_cnt = 0
    with out_path.open("a", encoding="utf-8") as fh:
        for pk, dom, req_sub, prompt in tasks:
            rec, errs = synthesize_verified_record(
                prompt_key=pk,
                domain=dom,
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt,
                required_substrings=[req_sub],
                require_block_types=["svelte"],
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

    print(json.dumps({"generator": "gen_svelte5_ecosystem_gaps", "passed": ok_cnt, "failed": fail_cnt, "out": str(out_path)}))


if __name__ == "__main__":
    main()
