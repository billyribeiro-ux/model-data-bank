#!/usr/bin/env node
/**
 * Real Svelte 5.64.0 + TypeScript 7.1.2 + Oxlint 1.100.0 sandbox verifier.
 * Reads NDJSON lines from stdin:
 *   { "id": "...", "svelte_blocks": [...], "ts_blocks": [...], "strict_tsc": false, "deny_warnings": false, "deny_oxlint_warnings": false }
 * Outputs NDJSON lines to stdout:
 *   { "id": "...", "ok": bool, "svelte_checked": int, "ts_checked": int, "errors": [...], "warnings": [...] }
 */
import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { transformSync } from "amaro";
import { compile } from "svelte/compiler";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OXLINT_BIN = path.join(__dirname, "node_modules/.bin/oxlint");
const TSC_BIN = path.join(__dirname, "node_modules/.bin/tsc");

const cliStrictTsc = process.argv.includes("--strict-tsc");
const cliDenyWarnings = process.argv.includes("--deny-warnings");
const cliDenyOxlintWarnings = cliDenyWarnings || process.argv.includes("--deny-oxlint-warnings");

function verifySvelteBlock(code, idx) {
  const errors = [];
  const warnings = [];
  try {
    const res = compile(code, {
      filename: `Block_${idx}.svelte`,
      runes: true,
      generate: "client",
      dev: false,
    });
    for (const w of res.warnings || []) {
      warnings.push(`svelte_warn[${idx}]:${w.code || w.message}`);
    }
  } catch (err) {
    errors.push(`svelte_compile_err[${idx}]:${err.code || err.name}:${String(err.message || err).slice(0, 180)}`);
  }
  return { errors, warnings };
}

function verifyTsSyntax(code, idx) {
  try {
    transformSync(code, { mode: "strip-only" });
    return null;
  } catch (err) {
    return `ts_syntax_err[${idx}]:${String(err.message || err).slice(0, 180)}`;
  }
}

async function main() {
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  const records = [];
  for await (const line of rl) {
    if (!line.trim()) continue;
    records.push(JSON.parse(line));
  }

  const tmpDir = fs.mkdtempSync(path.join(__dirname, ".tmp-verify-"));
  const tsFileToRec = new Map();
  const recResults = new Map();

  try {
    for (const rec of records) {
      const id = String(rec.id);
      const svBlocks = Array.isArray(rec.svelte_blocks) ? rec.svelte_blocks : [];
      const tsBlocks = Array.isArray(rec.ts_blocks) ? rec.ts_blocks : [];
      const errors = [];
      const warnings = [];

      for (let i = 0; i < svBlocks.length; i++) {
        const r = verifySvelteBlock(svBlocks[i], i);
        errors.push(...r.errors);
        if (cliDenyWarnings || rec.deny_warnings) errors.push(...r.warnings);
        else warnings.push(...r.warnings);
      }

      for (let i = 0; i < tsBlocks.length; i++) {
        const synErr = verifyTsSyntax(tsBlocks[i], i);
        if (synErr) {
          errors.push(synErr);
        } else {
          const safeId = "snippet_" + tsFileToRec.size;
          const fname = path.join(tmpDir, `${safeId}_${i}.ts`);
          fs.writeFileSync(fname, tsBlocks[i], "utf8");
          tsFileToRec.set(fname, { id, idx: i, strictTsc: Boolean(rec.strict_tsc || cliStrictTsc), denyWarnings: Boolean(rec.deny_warnings || rec.deny_oxlint_warnings || cliDenyOxlintWarnings) });
        }
      }

      recResults.set(id, {
        id,
        ok: errors.length === 0,
        svelte_checked: svBlocks.length,
        ts_checked: tsBlocks.length,
        errors,
        warnings,
      });
    }

    // Batch oxlint across all syntactically valid TS blocks
    if (tsFileToRec.size > 0) {
      let stdout = "";
      try {
        stdout = execFileSync(OXLINT_BIN, ["--no-ignore=vcs", "--format", "json", tmpDir], {
          cwd: __dirname,
          encoding: "utf8",
          maxBuffer: 64 * 1024 * 1024,
        });
      } catch (err) {
        stdout = String(err.stdout || "");
      }
      // The bank's Git allowlist excludes scratch files. Ensure every block was actually linted.
      const parsed = JSON.parse(stdout);
      if (!Array.isArray(parsed.diagnostics) || parsed.number_of_files !== tsFileToRec.size) {
        throw new Error(`Oxlint checked ${parsed.number_of_files} of ${tsFileToRec.size} snippets`);
      }
      for (const diag of parsed.diagnostics) {
        const fname = path.resolve(__dirname, diag.filename || "");
        const meta = tsFileToRec.get(fname);
        if (!meta) throw new Error(`Unknown lint target: ${fname}`);
        const res = recResults.get(meta.id);
        const sev = String(diag.severity || "warning").toLowerCase();
        const msg = `oxlint[${meta.idx}]:${diag.code || "rule"}:${String(diag.message || "").slice(0, 140)}`;
        if (sev === "error" || meta.denyWarnings) {
          res.errors.push(msg);
        } else {
          res.warnings.push(msg);
        }
      }
    }

    // Optional strict tsc --noEmit for records requesting semantic typechecking
    const tscFiles = [...tsFileToRec.entries()].filter(([, m]) => m.strictTsc).map(([f]) => f);
    if (tscFiles.length > 0) {
      const tscCfg = path.join(tmpDir, "tsconfig.verify.json");
      fs.writeFileSync(
        tscCfg,
        JSON.stringify({
          extends: path.join(__dirname, "tsconfig.json"),
          files: tscFiles,
        }),
        "utf8"
      );
      let out = "";
      try {
        out = execFileSync(TSC_BIN, ["-p", tscCfg, "--noEmit", "--pretty", "false"], {
          cwd: __dirname,
          encoding: "utf8",
          maxBuffer: 64 * 1024 * 1024,
        });
      } catch (err) {
        out = String(err.stdout || "") + "\n" + String(err.stderr || "");
        if (!out.includes("error TS")) throw err;
      }
      const tscLineRe = /^(.+?)\(\d+,\d+\):\s+error\s+(TS\d+):\s+(.+)$/;
      for (const line of out.split("\n")) {
        const m = tscLineRe.exec(line.trim());
        if (!m) {
          if (line.includes("error TS")) throw new Error(line);
          continue;
        }
        const fname = path.resolve(__dirname, m[1]);
        const meta = tsFileToRec.get(fname);
        if (!meta) throw new Error(line);
        // Ignore missing relative project imports like ./foo or #lib/foo for standalone snippet checks
        const code = m[2];
        const detail = m[3];
        if (code === "TS2307" && (detail.includes("'./") || detail.includes("'../") || detail.includes("'#lib/") || detail.includes("'$app/"))) {
          continue;
        }
        recResults.get(meta.id).errors.push(`tsc[${meta.idx}]:${code}:${detail.slice(0, 160)}`);
      }
    }

    for (const res of recResults.values()) {
      res.ok = res.errors.length === 0;
      process.stdout.write(JSON.stringify(res) + "\n");
    }
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
