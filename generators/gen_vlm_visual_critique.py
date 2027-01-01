#!/usr/bin/env python3
"""
Phase B Generator 8: vlm-visual-critique gaps (Sakae Design flagship vertical).
Pairs real verified screenshots from `assets/images/`
with structured VLM visual critique + compiler-verified Svelte 5.64.0 OKLCH CSS/a11y/layout fix code.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_core import BANK, check_bans, extract_fences, load_done_keys, norm, verify_blocks

ASSETS_DIR = BANK / "assets/images"

SYSTEM_PROMPT = """You are a principal design engineer performing pixel-accurate visual UI/UX critique and surgical Svelte 5.64.0 + Vanilla OKLCH CSS remediation (Jan 1, 2027 stack).

Hard rules (fail-closed verified by svelte@5.64.0, tsc@7.1.2, oxlint@1.100.0):
- Diagnose concrete visual issues visible in the screenshot: typography hierarchy, APCA contrast, spacing/alignment, responsive overflow, focus states, or visual clutter.
- Provide a surgical, self-contained ```svelte remediation component using Svelte 5 runes (`$state`, `$props`, `{@attach}`) and vanilla OKLCH CSS (`oklch()`, `@container`, `@starting-style`, `prefers-reduced-motion`).
- NEVER use Tailwind, Lucide, Svelte 4 syntax (`export let`, `on:click`, `<slot>`), or `svelte-check`."""


def call_vlm_teacher(endpoint: str, model: str, img_path: Path, prompt: str) -> tuple[str, str]:
    b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
    ext = img_path.suffix.lstrip(".").lower()
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
    body = json.dumps(
        {
            "model": model,
            "temperature": 0.55,
            "max_tokens": 3072,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                        {"type": "text", "text": prompt},
                    ],
                },
            ],
        }
    ).encode("utf-8")
    req = urllib.request.Request(endpoint.rstrip("/") + "/v1/chat/completions", data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    msg = data["choices"][0]["message"]
    return str(msg.get("reasoning_content") or "").strip(), str(msg.get("content") or "").strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="swift-qwen4-35b-a3b")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--out", default=str(BANK / "inbox/phase_b_vlm_critique/records.jsonl"))
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = load_done_keys(out_path)

    imgs = sorted(p for p in ASSETS_DIR.glob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
    tasks = [p for p in imgs if f"vlm_crit_{p.stem[:16]}" not in done][: args.limit]

    ok_cnt = fail_cnt = 0
    prompt = "Inspect this rendered UI screenshot for typography hierarchy, APCA contrast, spacing, and mobile/desktop responsiveness. Provide a structured visual critique followed by a surgical Svelte 5.64.0 + Vanilla OKLCH CSS fix."

    with out_path.open("a", encoding="utf-8") as fh:
        for img_p in tasks:
            pk = f"vlm_crit_{img_p.stem[:16]}"
            try:
                reasoning, content = call_vlm_teacher(args.endpoint, args.model, img_p, prompt)
                blocks = extract_fences(content)
                errs = check_bans(content, reasoning, blocks["svelte"])
                if not blocks["svelte"]:
                    errs.append("missing_svelte_remediation")
                if not errs:
                    errs.extend(verify_blocks(pk, blocks, strict_tsc=False, deny_oxlint_warnings=False))
                if not errs:
                    rec_id = hashlib.sha256((pk + "\n" + norm(content)).encode("utf-8")).hexdigest()
                    asst = {"role": "assistant", "content": content}
                    if reasoning:
                        asst["reasoning_content"] = reasoning
                    rec = {
                        "record_id": rec_id,
                        "prompt_key": pk,
                        "revision": 1,
                        "domain": "vlm-visual-critique",
                        "images": [str(img_p)],
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "image", "image": str(img_p)},
                                    {"type": "text", "text": prompt},
                                ],
                            },
                            asst,
                        ],
                    }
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

    print(json.dumps({"generator": "gen_vlm_visual_critique", "passed": ok_cnt, "failed": fail_cnt, "out": str(out_path)}))


if __name__ == "__main__":
    main()
