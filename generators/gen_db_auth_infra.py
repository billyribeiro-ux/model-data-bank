#!/usr/bin/env python3
"""
Phase B Generator 5: database-auth-backend & infra gaps (Jan 1, 2027).
Covers: ioredis@6.2.0 / Redis, Caddyfile, multi-stage pnpm+vp Dockerfile,
drizzle-orm@0.45.4 + Postgres RLS/transactions, better-auth@1.7.32 orgs/RBAC/SSO.
Gated by svelte-ts-sandbox + infra-verifier.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_core import BANK, load_done_keys, load_firewall, synthesize_verified_record

SYSTEM_PROMPT = """You are a principal full-stack database, auth, and infrastructure engineer (Jan 1, 2027 stack).

Hard rules (fail-closed verified by tsc@7.1.2 --noEmit strict, oxlint@1.100.0 --deny-warnings, and infra-verifier):
- Package manager: `pnpm` and `vp` (vite-plus) ONLY. NEVER use `npm`, `npx`, `yarn`, or `bun`.
- Locked packages: `drizzle-orm@0.45.4`, `better-auth@1.7.32`, `valibot@1.6.0`, `ioredis@6.2.0`, `postgres@4.4.0`, `@neondatabase/serverless@1.2.2`.
- Strict TypeScript: zero `: any`, zero unused variables.
- Dockerfiles must be multi-stage, non-root runtime, pinned Node 26 or distroless, using `pnpm` + `vp`.
- Caddyfiles must have valid balanced blocks, security headers, zstd/gzip compression, and clean reverse_proxy directives.
- SQL must be valid PostgreSQL DDL/DML/RLS with balanced parentheses and explicit tenant isolation."""

SPECS = [
    (
        "ioredis_sliding_window_ratelimit",
        "ioredis",
        ["ts"],
        "Write a production TypeScript 7.1.2 Redis sliding-window rate limiter using `ioredis@6.2.0` (`Redis`) with atomic Lua `eval`, typed result interface, and fail-closed error handling.",
    ),
    (
        "caddyfile_sveltekit_axum_mtls",
        "reverse_proxy",
        ["caddyfiles"],
        "Write a production `Caddyfile` for a SvelteKit 3.7 frontend + Axum 0.8.9 API backend with automatic TLS, zstd/gzip compression, strict CSP/HSTS headers, `/api/*` upstream proxy with health checks, and clean rate/body limits. Put it in a ```caddyfile fence.",
    ),
    (
        "dockerfile_pnpm_vp_sveltekit",
        "pnpm",
        ["dockerfiles"],
        "Write a multi-stage production `Dockerfile` for a SvelteKit 3.7 + `vite-plus` (`vp`) + `pnpm` 12 app on `node:26-slim` with `pnpm install --frozen-lockfile`, `vp build`, pruned production node_modules, and a non-root `USER node` final stage. Put it in a ```dockerfile fence.",
    ),
    (
        "drizzle_postgres_rls_tx",
        "drizzle-orm",
        ["ts", "sql_blocks"],
        "Write a production PostgreSQL Row-Level Security (RLS) migration in ```sql plus a TypeScript 7.1.2 `drizzle-orm@0.45.4` transactional tenant helper in ```ts that sets `SET LOCAL app.tenant_id` inside `db.transaction()` before querying tenant-scoped invoices.",
    ),
    (
        "better_auth_orgs_rbac",
        "better-auth",
        ["ts"],
        "Write a production TypeScript 7.1.2 `better-auth@1.7.32` server configuration with Drizzle adapter (`drizzleAdapter`), `organization` plugin, strict role permissions, and Valibot 1.6.0 environment validation.",
    ),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="nemotron-cascade-3-30b-a3b-mlx-8bit")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-retries", type=int, default=3)
    ap.add_argument("--out", default=str(BANK / "inbox/phase_b_db_auth_infra/records.jsonl"))
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    firewall = load_firewall()
    done = load_done_keys(out_path)

    tasks = [(f"db_infra_{tag}", req_sub, btypes, prompt) for tag, req_sub, btypes, prompt in SPECS if f"db_infra_{tag}" not in done]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    ok_cnt = fail_cnt = 0
    with out_path.open("a", encoding="utf-8") as fh:
        for pk, req_sub, btypes, prompt in tasks:
            rec, errs = synthesize_verified_record(
                prompt_key=pk,
                domain="database-auth-backend",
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

    print(json.dumps({"generator": "gen_db_auth_infra", "passed": ok_cnt, "failed": fail_cnt, "out": str(out_path)}))


if __name__ == "__main__":
    main()
