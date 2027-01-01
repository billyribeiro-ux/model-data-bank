#!/usr/bin/env python3
"""
Shared rejection-sampling + compiler-guided-repair core for model-data-bank Phase B generators.
Zero synthetic templates: every row is synthesized by a real teacher model and fail-closed
verified against the live Jan 1, 2027 compiler/linter/ban/firewall harnesses.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

BANK = Path(__file__).resolve().parents[1]
FIREWALL_PATH = BANK / "eval_firewall/EVAL_FIREWALL_MASTER.jsonl"
SVELTE_HARNESS = BANK / "harnesses/svelte-ts-sandbox/verify_ts_project.mjs"
RUST_HARNESS = BANK / "harnesses/rust-workspace/verify_rust_block.py"
INFRA_HARNESS = BANK / "harnesses/infra-verifier/verify_infra_block.py"

FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)[^\n]*\n(.*?)```", re.DOTALL)
THINK_RE = re.compile(r"^\s*<think>(.*?)</think>\s*", re.DOTALL)

HARD_BANS = {
    "ban_svelte_check": re.compile(r"\bsvelte-check\b"),
    "ban_chrono_crate": re.compile(r"\bchrono::"),
    "ban_curtainsjs": re.compile(r"\bcurtainsjs\b"),
    "ban_lucide": re.compile(r"\blucide-(?:svelte|react)\b"),
    "ban_tailwind": re.compile(r"(?:@tailwindcss/vite|\btailwindcss\b)"),
    "ban_svelte4_legacy": re.compile(
        r"(?:from\s+['\"]svelte/store['\"]|from\s+['\"]\$app/stores['\"]|\bexport\s+let\s+\w+|\bcreateEventDispatcher\b|<slot\b)"
    ),
    "ban_legacy_pkg_mgr": re.compile(
        r"(?:^|[\s`\"';&|])(?:npx\s+|npm\s+(?:install|ci|run|exec|test|init)\b|yarn\s+(?:add|install|run|test)\b|bun\s+(?:add|install|run|test|x)\b)",
        re.M,
    ),
    "ban_host_path": re.compile(r"/Users/[A-Za-z0-9_.-]+/"),
    "ban_ts_colon_any": re.compile(r":\s*any\b"),
    "ban_legacy_kit_imports": re.compile(r"(?:['\"]\$lib/|\$app/environment\b|\bsvelte\.config\.js\b)"),
}
SVELTE4_ON_DIR_RE = re.compile(
    r"\bon:(?:click|input|submit|change|keydown|keyup|focus|blur|mousedown|mouseup|pointerdown|pointerup|wheel|scroll)="
)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def five_grams(text: str) -> set[str]:
    toks = re.findall(r"[a-z0-9_]+", text.lower())
    if len(toks) < 5:
        return set()
    return {" ".join(toks[i : i + 5]) for i in range(len(toks) - 4)}


def load_firewall() -> list[tuple[str, str, set[str]]]:
    fw: list[tuple[str, str, set[str]]] = []
    if not FIREWALL_PATH.exists():
        return fw
    with FIREWALL_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            obj = json.loads(line)
            fg = five_grams(obj["prompt"])
            if fg:
                fw.append((obj["suite"], obj["eval_id"], fg))
    return fw


def check_firewall(prompt: str, firewall: list[tuple[str, str, set[str]]]) -> str | None:
    p_fg = five_grams(prompt[:3000])
    if not p_fg:
        return None
    for suite, eid, fw_fg in firewall:
        inter = len(p_fg & fw_fg)
        if inter > 0 and (inter / len(p_fg | fw_fg)) >= 0.50:
            return f"eval_firewall_leak:{suite}:{eid}"
    return None


def extract_fences(content: str) -> dict[str, list[str]]:
    sv, ts, rs, dockers, caddies, sqls, redises = [], [], [], [], [], [], []
    for lang, body in FENCE_RE.findall(content or ""):
        lg = lang.lower().strip()
        b = body.strip()
        if len(b) < 12:
            continue
        if lg == "svelte":
            sv.append(b)
        elif lg in ("ts", "typescript"):
            ts.append(b)
        elif lg in ("rust", "rs"):
            if any(k in b for k in ("fn ", "struct ", "enum ", "impl ", "use ", "pub ", "mod ")):
                rs.append(b)
        elif lg in ("dockerfile", "docker"):
            dockers.append(b)
        elif lg in ("caddyfile", "caddy"):
            caddies.append(b)
        elif lg in ("sql", "postgresql", "postgres"):
            sqls.append(b)
        elif lg == "redis":
            redises.append(b)
    return {
        "svelte": sv,
        "ts": ts,
        "rust": rs,
        "dockerfiles": dockers,
        "caddyfiles": caddies,
        "sql_blocks": sqls,
        "redis_blocks": redises,
    }


def check_bans(content: str, reasoning: str, svelte_blocks: list[str]) -> list[str]:
    errs: list[str] = []
    for name, pat in HARD_BANS.items():
        if pat.search(content):
            errs.append(name)
        elif name in ("ban_svelte_check", "ban_chrono_crate") and pat.search(reasoning):
            errs.append(f"{name}_in_reasoning")
    if any(SVELTE4_ON_DIR_RE.search(b) for b in svelte_blocks):
        errs.append("ban_svelte4_on_dir_in_svelte")
    if "<think>" in content or "</think>" in content:
        errs.append("inline_think_hazard")
    return errs


def verify_blocks(
    rid: str,
    blocks: dict[str, list[str]],
    *,
    strict_tsc: bool = True,
    deny_oxlint_warnings: bool = True,
    rust_target: str = "auto",
    cargo_check: bool = True,
    clippy: bool = False,
) -> list[str]:
    errs: list[str] = []

    if blocks["svelte"] or blocks["ts"]:
        payload = {
            "id": rid,
            "svelte_blocks": blocks["svelte"],
            "ts_blocks": blocks["ts"],
            "strict_tsc": strict_tsc,
            "deny_oxlint_warnings": deny_oxlint_warnings,
        }
        p = subprocess.run(
            ["node", "--no-warnings", str(SVELTE_HARNESS)],
            input=json.dumps(payload, ensure_ascii=False) + "\n",
            text=True,
            capture_output=True,
            timeout=60,
        )
        if p.returncode != 0:
            errs.append(f"svelte_harness_crash:{p.stderr[:180]}")
        else:
            for ln in p.stdout.splitlines():
                if ln.strip():
                    res = json.loads(ln)
                    if not res["ok"]:
                        errs.extend(res["errors"])

    if blocks["rust"]:
        payload = {
            "id": rid,
            "rust_blocks": blocks["rust"],
            "target": rust_target,
            "cargo_check": cargo_check,
            "clippy": clippy,
        }
        p = subprocess.run(
            ["python3", str(RUST_HARNESS)],
            input=json.dumps(payload, ensure_ascii=False) + "\n",
            text=True,
            capture_output=True,
            timeout=120,
        )
        if p.returncode != 0:
            errs.append(f"rust_harness_crash:{p.stderr[:180]}")
        else:
            for ln in p.stdout.splitlines():
                if ln.strip():
                    res = json.loads(ln)
                    if not res["ok"]:
                        errs.extend(res["errors"])

    if any(blocks[k] for k in ("dockerfiles", "caddyfiles", "sql_blocks", "redis_blocks")):
        payload = {
            "id": rid,
            "dockerfiles": blocks["dockerfiles"],
            "caddyfiles": blocks["caddyfiles"],
            "sql_blocks": blocks["sql_blocks"],
            "redis_blocks": blocks["redis_blocks"],
        }
        p = subprocess.run(
            ["python3", str(INFRA_HARNESS)],
            input=json.dumps(payload, ensure_ascii=False) + "\n",
            text=True,
            capture_output=True,
            timeout=30,
        )
        if p.returncode != 0:
            errs.append(f"infra_harness_crash:{p.stderr[:180]}")
        else:
            for ln in p.stdout.splitlines():
                if ln.strip():
                    res = json.loads(ln)
                    if not res["ok"]:
                        errs.extend(res["errors"])

    return errs


def call_teacher(
    endpoint: str,
    model: str,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    timeout: int = 180,
) -> tuple[str, str]:
    """Call OpenAI-compatible local oMLX/llama-server endpoint; return (reasoning_content, content)."""
    url = endpoint.rstrip("/") + "/v1/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    msg = data["choices"][0]["message"]
    content = str(msg.get("content") or "")
    reasoning = str(msg.get("reasoning_content") or "")
    if not reasoning and "<think>" in content:
        m = THINK_RE.match(content)
        if m:
            reasoning = m.group(1).strip()
            content = content[m.end() :].lstrip("\n")
    return reasoning.strip(), content.strip()


def load_done_keys(out_path: Path) -> set[str]:
    done: set[str] = set()
    if not out_path.exists():
        return done
    with out_path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
                pk = obj.get("prompt_key")
                if pk:
                    done.add(pk)
            except Exception:
                continue
    return done


def synthesize_verified_record(
    *,
    prompt_key: str,
    domain: str,
    system_prompt: str,
    user_prompt: str,
    required_substrings: list[str],
    require_block_types: list[str],
    endpoint: str,
    model: str,
    firewall: list[tuple[str, str, set[str]]],
    max_retries: int = 3,
    strict_tsc: bool = True,
    deny_oxlint_warnings: bool = True,
    rust_target: str = "auto",
    cargo_check: bool = True,
    clippy: bool = False,
) -> tuple[dict[str, Any] | None, list[str]]:
    fw_err = check_firewall(user_prompt, firewall)
    if fw_err:
        return None, [fw_err]

    conv = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    last_errs: list[str] = []

    for attempt in range(1, max_retries + 1):
        try:
            reasoning, content = call_teacher(endpoint, model, conv, temperature=0.65 if attempt == 1 else 0.4)
        except Exception as exc:
            last_errs = [f"teacher_call_err:{exc}"]
            time.sleep(1.0)
            continue

        if not content:
            last_errs = ["empty_content"]
            continue

        blocks = extract_fences(content)
        errs = check_bans(content, reasoning, blocks["svelte"])
        for req_type in require_block_types:
            if not blocks.get(req_type):
                errs.append(f"missing_required_block:{req_type}")
        for sub in required_substrings:
            if sub not in content:
                errs.append(f"missing_required_api:{sub}")

        if not errs:
            errs.extend(
                verify_blocks(
                    f"{prompt_key}_a{attempt}",
                    blocks,
                    strict_tsc=strict_tsc,
                    deny_oxlint_warnings=deny_oxlint_warnings,
                    rust_target=rust_target,
                    cargo_check=cargo_check,
                    clippy=clippy,
                )
            )

        if not errs:
            rec_id = hashlib.sha256((norm(user_prompt) + "\n|||\n" + norm(content)).encode("utf-8")).hexdigest()
            asst_msg: dict[str, Any] = {"role": "assistant", "content": content}
            if reasoning:
                asst_msg["reasoning_content"] = reasoning
            return (
                {
                    "record_id": rec_id,
                    "prompt_key": prompt_key,
                    "revision": 1,
                    "domain": domain,
                    "messages": [
                        {"role": "user", "content": user_prompt},
                        asst_msg,
                    ],
                    "generator_meta": {
                        "teacher_model": model,
                        "attempts": attempt,
                        "verified_dec_24_2026": True,
                    },
                },
                [],
            )

        last_errs = errs
        if attempt < max_retries:
            conv = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
                {"role": "assistant", "content": content},
                {
                    "role": "user",
                    "content": (
                        "Your previous response failed automated Jan 1, 2027 compiler/lint/contract verification with:\n"
                        + "\n".join(f"- {e}" for e in errs[:8])
                        + "\n\nFix ALL of these issues and return the complete, corrected, self-contained response."
                    ),
                },
            ]

    return None, last_errs
