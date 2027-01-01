#!/usr/bin/env node
/**
 * High-speed batch compiler verifier for model-data-bank.
 * Reads JSONL from stdin: { id, svelte_blocks: [str], ts_blocks: [str] }
 * Writes JSONL to stdout: { id, ok, errors: [str], svelte_checked, ts_checked }
 */
import readline from "node:readline";
import { createRequire } from "node:module";

const require = createRequire(new URL("../harnesses/svelte-ts-sandbox/package.json", import.meta.url));
const svelteCompiler = require("svelte/compiler");
const { transformSync } = require("amaro");

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });

rl.on("line", (line) => {
  if (!line.trim()) return;
  let item;
  try {
    item = JSON.parse(line);
  } catch {
    return;
  }
  const errors = [];
  let svelteChecked = 0;
  let tsChecked = 0;

  for (let i = 0; i < (item.svelte_blocks || []).length; i++) {
    const code = item.svelte_blocks[i];
    if (!code || code.trim().length < 10) continue;
    svelteChecked++;
    try {
      const res = svelteCompiler.compile(code, {
        filename: `Check_${i}.svelte`,
        runes: true,
        generate: "client",
      });
      if (res.warnings && res.warnings.length > 0) {
        const codes = [...new Set(res.warnings.map((w) => w.code || "warn"))].slice(0, 4);
        errors.push(`svelte564_warn:${codes.join(",")}`);
      }
    } catch (err) {
      const codeName = err?.code || "compile_error";
      errors.push(`svelte564_err:${codeName}`);
    }
  }

  for (let i = 0; i < (item.ts_blocks || []).length; i++) {
    const code = item.ts_blocks[i];
    if (!code || code.trim().length < 10) continue;
    tsChecked++;
    try {
      transformSync(code, { mode: "strip-only" });
    } catch (err) {
      const codeName = err?.code === "UnsupportedSyntax"
        ? "ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX"
        : "ERR_INVALID_TYPESCRIPT_SYNTAX";
      errors.push(`ts_parse_err:${codeName}`);
    }
  }

  process.stdout.write(
    JSON.stringify({
      id: item.id,
      ok: errors.length === 0,
      errors: [...new Set(errors)],
      svelte_checked: svelteChecked,
      ts_checked: tsChecked,
    }) + "\n"
  );
});
