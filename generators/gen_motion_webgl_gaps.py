#!/usr/bin/env python3
"""
Phase B Generator 1: animations-motion-webgl gaps (Sakae Design flagship vertical).
Covers Jan 1, 2027 live versions of:
  three@0.188.0 (including WebGPU/TSL), troika-three-text@0.54.0, postprocessing@6.39.7,
  pixi.js@8.24.0, matter-js@0.20.0, animejs@5.1.0, lottie-web@5.13.0, simplex-noise@4.0.3,
  canvas-confetti@1.9.4, tempus@1.0.0, and GSAP 3.15.1 plugins (InertiaPlugin, CustomEase,
  Observer, Draggable, MotionPathPlugin, ScrambleTextPlugin, MorphSVGPlugin, DrawSVGPlugin,
  Flip, SplitText) — all inside Svelte 5.64.0 ({@attach}, runes, OKLCH CSS, prefers-reduced-motion).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_core import BANK, load_done_keys, load_firewall, synthesize_verified_record

SYSTEM_PROMPT = """You are a principal creative technologist building enterprise-grade Svelte 5.64.0 + TypeScript 7.1.2 motion, WebGL, and 2D/3D interaction components (Jan 1, 2027 stack).

Hard rules (fail-closed verified by svelte@5.64.0, tsc@7.1.2 --noEmit strict, and oxlint@1.100.0 --deny-warnings):
- Svelte 5 runes ONLY (`$state`, `$derived`, `$effect`, `$props`, `{@attach}`). NEVER use `export let`, `$:`, `on:click`, `<slot>`, `createEventDispatcher`, or `svelte/store`.
- Styling: Vanilla scoped `<style>` with `oklch()` colors, CSS custom properties, and responsive `@media (prefers-reduced-motion: reduce)`. NEVER use Tailwind or Lucide.
- Strict TypeScript: zero `: any`, zero unused variables, zero `curtainsjs`.
- Every animation/WebGL/RAF/physics/resize listener MUST return a complete cleanup function (cancelAnimationFrame, dispose geometries/materials/renderers, kill GSAP timelines/triggers, remove listeners).
- Output clean, self-contained ```svelte and/or ```ts fenced blocks with zero placeholder comments."""

# Diverse task matrix: (library_tag, required_substring, block_types, scenarios)
LIBRARY_SPECS = [
    (
        "troika_three_text",
        "troika-three-text",
        ["svelte"],
        [
            "Build a 3D kinetic editorial masthead in Svelte 5.64.0 using `three@0.188.0` and `troika-three-text` (`Text`) inside `{@attach}` with pointer parallax, crisp SDF glyph rendering, ResizeObserver, `prefers-reduced-motion`, and full WebGL disposal.",
            "Build an interactive 3D architectural wayfinding plinth using `three` and `troika-three-text` in Svelte 5 where users switch between 3 museum wing labels with smooth camera lerp, tabular telemetry readout, and zero leaked RAFs.",
        ],
    ),
    (
        "postprocessing_three",
        "postprocessing",
        ["svelte"],
        [
            "Build a `three@0.188.0` + `postprocessing` (`EffectComposer`, `RenderPass`, `EffectPass`, `BloomEffect`, `VignetteEffect`) chromatic crystal showcase in Svelte 5 `{@attach}` with intensity slider, reduced-motion static frame fallback, and full disposal.",
            "Build a real-time depth-of-field product turntable using `three` + `postprocessing` (`EffectComposer`, `DepthOfFieldEffect`, `ToneMappingEffect`) in Svelte 5 with OKLCH studio chrome and clean unmount teardown.",
        ],
    ),
    (
        "gsap_inertia_draggable",
        "Draggable",
        ["svelte"],
        [
            "Build a tactile horizontal lookbook filmstrip in Svelte 5.64.0 using `gsap@3.15.1`, `Draggable`, and `InertiaPlugin` inside `{@attach}` with snap-to-card bounds, keyboard arrow navigation, OKLCH index indicator, and `prefers-reduced-motion` instant snap.",
            "Build a magnetic radial dial selector using `gsap`, `Draggable` (`type: 'rotation'`), and `InertiaPlugin` in Svelte 5 with 8 detents, live angle `$state`, accessible `<input type='range'>` mirror, and full cleanup.",
        ],
    ),
    (
        "gsap_observer_customease",
        "CustomEase",
        ["svelte"],
        [
            "Build a 4-chapter full-bleed editorial deck in Svelte 5.64.0 using `gsap/Observer` and `gsap/CustomEase` inside `{@attach}` with wheel/touch/keyboard chapter transitions, custom bezier choreography, and reduced-motion crossfade.",
            "Build a tactile kinetic split-curtain hero using `gsap/Observer` and `gsap/CustomEase` in Svelte 5 that responds to vertical wheel velocity with clamped progress and full `Observer.kill()` cleanup.",
        ],
    ),
    (
        "pixi_v8_canvas",
        "pixi.js",
        ["svelte"],
        [
            "Build an interactive 2D WebGL particle constellation card in Svelte 5.64.0 using `pixi.js@8.24.0` (`Application`, `Graphics`, async `app.init`) inside `{@attach}` with pointer repulsion, HiDPI resize, reduced-motion freeze, and `app.destroy(true)` cleanup.",
            "Build a high-frequency financial order-book heatwave canvas using `pixi.js@8.24.0` in Svelte 5 with OKLCH legend controls, play/pause `$state`, and clean Pixi renderer disposal.",
        ],
    ),
    (
        "matter_js_physics",
        "matter-js",
        ["svelte"],
        [
            "Build a tactile 2D rigid-body badge pile in Svelte 5.64.0 using `matter-js` (`Engine`, `Bodies`, `Composite`, `Runner`) rendered on HTML5 Canvas inside `{@attach}` with pointer drag, gravity toggle, reduced-motion static grid, and full runner/engine cleanup.",
        ],
    ),
    (
        "animejs_v5",
        "animejs",
        ["svelte"],
        [
            "Build a precision staggered Bento telemetry grid entrance in Svelte 5.64.0 using `animejs@5.1.0` (`animate`, `stagger`) inside `{@attach}` with replay control, OKLCH surface hierarchy, and `prefers-reduced-motion` bypass.",
        ],
    ),
    (
        "lottie_web",
        "lottie-web",
        ["svelte"],
        [
            "Build a scroll-scrubbed vector emblem player in Svelte 5.64.0 using `lottie-web` (`lottie.loadAnimation`) inside `{@attach}` with manual frame scrub slider, play/pause `$state`, reduced-motion final-frame settle, and `anim.destroy()` cleanup.",
        ],
    ),
    (
        "simplex_noise_flow",
        "simplex-noise",
        ["svelte"],
        [
            "Build a generative topographic contour field in Svelte 5.64.0 using `simplex-noise` (`createNoise3D`) on Canvas2D inside `{@attach}` with seed/frequency controls, OKLCH contour palette, reduced-motion single-frame render, and RAF cleanup.",
        ],
    ),
    (
        "canvas_confetti",
        "canvas-confetti",
        ["svelte"],
        [
            "Build a milestone release celebration banner in Svelte 5.64.0 using `canvas-confetti` (`confetti.create(canvas, { resize: true, useWorker: false })`) inside `{@attach}` that respects `prefers-reduced-motion` (skips burst) and calls `instance.reset()` on unmount.",
        ],
    ),
    (
        "tempus_raf",
        "tempus",
        ["svelte"],
        [
            "Build a unified single-RAF spring cursor & marquee ticker in Svelte 5.64.0 using `tempus` (`Tempus.add`) inside `{@attach}` with smooth velocity damping, reduced-motion guard, and `unsubscribe()` cleanup.",
        ],
    ),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="swift-qwen4-35b-a3b")
    ap.add_argument("--limit", type=int, default=0, help="Max tasks to run (0 = all)")
    ap.add_argument("--max-retries", type=int, default=3)
    ap.add_argument("--out", default=str(BANK / "inbox/phase_b_motion_webgl/records.jsonl"))
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    firewall = load_firewall()
    done = load_done_keys(out_path)

    tasks = []
    for tag, req_sub, btypes, prompts in LIBRARY_SPECS:
        for idx, prompt in enumerate(prompts):
            pk = f"motion_{tag}_{idx:03d}"
            if pk not in done:
                tasks.append((pk, tag, req_sub, btypes, prompt))
    if args.limit > 0:
        tasks = tasks[: args.limit]

    ok_cnt = 0
    fail_cnt = 0
    with out_path.open("a", encoding="utf-8") as fh:
        for pk, tag, req_sub, btypes, prompt in tasks:
            rec, errs = synthesize_verified_record(
                prompt_key=pk,
                domain="animations-motion-webgl",
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt,
                required_substrings=[req_sub],
                require_block_types=btypes,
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

    print(json.dumps({"generator": "gen_motion_webgl_gaps", "passed": ok_cnt, "failed": fail_cnt, "out": str(out_path)}))


if __name__ == "__main__":
    main()
