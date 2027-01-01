#!/usr/bin/env python3
"""
Phase B Generator 9: code-review-auditor stack-lock cases (Jan 1, 2027).
Produces balanced PASS / FAIL / ESCALATE structured JSON audit verdicts enforcing
Jan 1, 2027 stack-lock & TS 7.1.2 / Rust 2024 rules.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_core import BANK, call_teacher, check_firewall, load_done_keys, load_firewall, norm

SYSTEM_PROMPT = """You are a principal Google-grade code-review auditor enforcing the Jan 1, 2027 stack lock.
Return ONLY a valid JSON object matching this exact schema:
{
  "verdict": "PASS" | "FAIL" | "ESCALATE",
  "summary": "concise 1-2 sentence technical verdict",
  "findings": [
    { "severity": "blocker" | "major" | "minor", "rule": "short_rule_id", "detail": "exact evidence and required modern replacement" }
  ]
}
For PASS verdicts, `findings` must be `[]`."""

AUDIT_CASES = [
    (
        "fail_reqwest_rustls_tls",
        "FAIL",
        "Review this Cargo.toml diff:\n```toml\nreqwest = { version = \"0.13.6\", features = [\"json\", \"rustls-tls\"], default-features = false }\nchrono = \"0.4\"\n```\nReturn your structured JSON audit verdict.",
    ),
    (
        "fail_svelte_check_npx",
        "FAIL",
        "Review this CI workflow step:\n```yaml\n- run: npx svelte-check --tsconfig ./tsconfig.json\n- run: npx playwright test\n```\nReturn your structured JSON audit verdict.",
    ),
    (
        "pass_clean_svelte5_vp",
        "PASS",
        "Review this Svelte 5.64.0 component and CI check:\n```svelte\n<script lang=\"ts\">\nlet { count = $bindable(0) }: { count?: number } = $props();\n</script>\n<button onclick={() => (count += 1)}>{count}</button>\n```\nCI runs: `pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp test run`.\nReturn your structured JSON audit verdict.",
    ),
    (
        "escalate_ambiguous_rls_migration",
        "ESCALATE",
        "Review this migration PR that drops a legacy `tenant_policies` table without a backup or rollback script and modifies production auth session TTLs without product sign-off:\n```sql\nDROP TABLE IF EXISTS tenant_policies CASCADE;\n```\nReturn your structured JSON audit verdict.",
    ),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="nemotron-cascade-3-30b-a3b-mlx-8bit")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=str(BANK / "inbox/phase_b_auditor_stacklock/records.jsonl"))
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    firewall = load_firewall()
    done = load_done_keys(out_path)

    tasks = [(f"audit_dec24_{tag}", expected, prompt) for tag, expected, prompt in AUDIT_CASES if f"audit_dec24_{tag}" not in done]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    ok_cnt = fail_cnt = 0
    with out_path.open("a", encoding="utf-8") as fh:
        for pk, expected_verdict, prompt in tasks:
            if check_firewall(prompt, firewall):
                fail_cnt += 1
                continue
            try:
                reasoning, raw = call_teacher(
                    args.endpoint,
                    args.model,
                    [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
                    temperature=0.3,
                    max_tokens=1536,
                )
                s = raw.find("{")
                e = raw.rfind("}")
                obj = json.loads(raw[s : e + 1])
                if obj.get("verdict") != expected_verdict:
                    raise ValueError(f"expected verdict {expected_verdict}, got {obj.get('verdict')}")
                if not isinstance(obj.get("findings"), list) or not isinstance(obj.get("summary"), str):
                    raise ValueError("invalid_audit_schema")
                clean_json = json.dumps(obj, indent=2, ensure_ascii=False)
                rec_id = hashlib.sha256((norm(prompt) + "\n|||\n" + norm(clean_json)).encode("utf-8")).hexdigest()
                asst = {"role": "assistant", "content": clean_json}
                if reasoning:
                    asst["reasoning_content"] = reasoning
                rec = {
                    "record_id": rec_id,
                    "prompt_key": pk,
                    "revision": 1,
                    "domain": "code-review-auditor",
                    "messages": [
                        {"role": "user", "content": prompt},
                        asst,
                    ],
                }
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                ok_cnt += 1
                print(f"[PASS] {pk} (verdict={expected_verdict})", flush=True)
            except Exception as exc:
                fail_cnt += 1
                print(f"[FAIL] {pk}: {exc}", flush=True)

    print(json.dumps({"generator": "gen_auditor_stacklock", "passed": ok_cnt, "failed": fail_cnt, "out": str(out_path)}))


if __name__ == "__main__":
    main()
