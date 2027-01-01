#!/usr/bin/env python3
"""
Infrastructure block verifier (Dockerfile, Caddyfile, SQL, Redis).
Reads NDJSON from stdin:
  { "id": "...", "dockerfiles": [...], "caddyfiles": [...], "sql_blocks": [...], "redis_blocks": [...] }
Outputs NDJSON to stdout:
  { "id": "...", "ok": bool, "checked": {...}, "errors": [...] }
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VALID_DOCKER_INSTR = {
    "FROM", "RUN", "CMD", "LABEL", "MAINTAINER", "EXPOSE", "ENV", "ADD", "COPY",
    "ENTRYPOINT", "VOLUME", "USER", "WORKDIR", "ARG", "ONBUILD", "STOPSIGNAL",
    "HEALTHCHECK", "SHELL",
}
BANNED_PKG_MGR_RE = re.compile(r"(?:^|[\s;&|])(?:npm\s+(?:install|ci|run|exec)|npx\s+|yarn\s+(?:add|install|run)|bun\s+(?:add|install|run|x))", re.M)
SQL_STMT_RE = re.compile(
    r"\b(?:SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|BEGIN|COMMIT|ROLLBACK|WITH|EXPLAIN|GRANT|REVOKE|SET|TRUNCATE|COMMENT|DO)\b",
    re.I,
)
REDIS_CMD_RE = re.compile(
    r"\b(?:GET|SET|DEL|EXPIRE|TTL|PTTL|INCR|DECR|HGET|HSET|HDEL|LPUSH|RPUSH|LPOP|RPOP|SADD|SREM|ZADD|ZREM|ZRANGE|XADD|XREAD|XREADGROUP|PUBLISH|SUBSCRIBE|MULTI|EXEC|EVAL|EVALSHA|SCRIPT|SCAN|ioredis|redis::|createClient)\b",
    re.I,
)


def check_balanced(text: str, pairs: tuple[tuple[str, str], ...]) -> str | None:
    stack: list[str] = []
    closing = {c: o for o, c in pairs}
    opening = {o for o, _ in pairs}
    in_sq = False
    in_dq = False
    esc = False
    for ch in text:
        if esc:
            esc = False
            continue
        if ch == "\\" and (in_sq or in_dq):
            esc = True
            continue
        if ch == "'" and not in_dq:
            in_sq = not in_sq
            continue
        if ch == '"' and not in_sq:
            in_dq = not in_dq
            continue
        if in_sq or in_dq:
            continue
        if ch in opening:
            stack.append(ch)
        elif ch in closing:
            if not stack or stack[-1] != closing[ch]:
                return f"unbalanced_{ch}"
            stack.pop()
    if in_sq or in_dq:
        return "unclosed_quote"
    if stack:
        return f"unclosed_{stack[-1]}"
    return None


def verify_dockerfile(code: str, idx: int) -> list[str]:
    errs: list[str] = []
    if BANNED_PKG_MGR_RE.search(code):
        errs.append(f"dockerfile[{idx}]:banned_pkg_mgr(use pnpm/vp)")
    # Merge line continuations
    merged_lines: list[str] = []
    buf = ""
    for raw in code.splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if s.endswith("\\"):
            buf += s[:-1] + " "
        else:
            merged_lines.append((buf + s).strip())
            buf = ""
    if buf.strip():
        errs.append(f"dockerfile[{idx}]:dangling_line_continuation")

    has_from = False
    for ln in merged_lines:
        instr = ln.split(None, 1)[0].upper()
        if instr not in VALID_DOCKER_INSTR:
            errs.append(f"dockerfile[{idx}]:invalid_instruction:{instr[:30]}")
            break
        if instr == "FROM":
            has_from = True
    if not has_from:
        errs.append(f"dockerfile[{idx}]:missing_FROM")

    if shutil.which("hadolint"):
        try:
            res = subprocess.run(["hadolint", "--no-fail", "-"], input=code, text=True, capture_output=True, timeout=10)
            for ln in res.stdout.splitlines():
                if "error:" in ln.lower():
                    errs.append(f"dockerfile[{idx}]:hadolint:{ln[:120]}")
        except Exception:
            pass
    return errs


def verify_caddyfile(code: str, idx: int) -> list[str]:
    errs: list[str] = []
    # Strip # line comments outside quotes before brace check
    stripped = "\n".join(re.sub(r"(?<!\\)#.*$", "", ln) for ln in code.splitlines())
    bal = check_balanced(stripped, (("{", "}"),))
    if bal:
        errs.append(f"caddyfile[{idx}]:{bal}")
    if not any(ln.strip() and not ln.strip().startswith("#") for ln in code.splitlines()):
        errs.append(f"caddyfile[{idx}]:empty")
    if shutil.which("caddy"):
        with tempfile.NamedTemporaryFile("w", suffix=".Caddyfile", delete=False) as tf:
            tf.write(code)
            tf_path = Path(tf.name)
        try:
            res = subprocess.run(
                ["caddy", "validate", "--config", str(tf_path), "--adapter", "caddyfile"],
                text=True,
                capture_output=True,
                timeout=10,
            )
            if res.returncode != 0:
                errs.append(f"caddyfile[{idx}]:caddy_validate:{(res.stderr or res.stdout).strip()[:160]}")
        finally:
            tf_path.unlink(missing_ok=True)
    return errs


def verify_sql(code: str, idx: int) -> list[str]:
    errs: list[str] = []
    # Strip -- comments and /* */ block comments
    cleaned = re.sub(r"/\*.*?\*/", " ", code, flags=re.S)
    cleaned = re.sub(r"--[^\n]*", " ", cleaned)
    if not SQL_STMT_RE.search(cleaned):
        errs.append(f"sql[{idx}]:no_valid_sql_statement")
    bal = check_balanced(cleaned, (("(", ")"),))
    if bal:
        errs.append(f"sql[{idx}]:{bal}")
    return errs


def verify_redis(code: str, idx: int) -> list[str]:
    errs: list[str] = []
    if not REDIS_CMD_RE.search(code):
        errs.append(f"redis[{idx}]:no_valid_redis_command_or_client")
    bal = check_balanced(code, (("(", ")"), ("{", "}")))
    if bal:
        errs.append(f"redis[{idx}]:{bal}")
    return errs


def main() -> None:
    for line in sys.stdin:
        if not line.strip():
            continue
        rec = json.loads(line)
        rid = str(rec["id"])
        dockers = rec.get("dockerfiles") or []
        caddies = rec.get("caddyfiles") or []
        sqls = rec.get("sql_blocks") or []
        redises = rec.get("redis_blocks") or []

        errors: list[str] = []
        for i, c in enumerate(dockers):
            errors.extend(verify_dockerfile(c, i))
        for i, c in enumerate(caddies):
            errors.extend(verify_caddyfile(c, i))
        for i, c in enumerate(sqls):
            errors.extend(verify_sql(c, i))
        for i, c in enumerate(redises):
            errors.extend(verify_redis(c, i))

        out = {
            "id": rid,
            "ok": len(errors) == 0,
            "checked": {
                "dockerfiles": len(dockers),
                "caddyfiles": len(caddies),
                "sql_blocks": len(sqls),
                "redis_blocks": len(redises),
            },
            "errors": errors,
        }
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
