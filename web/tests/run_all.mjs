// Runs every browser rules-engine test in this folder (Node 18+, no dependencies).
//
//   node web/tests/run_all.mjs              # all test_*.mjs + ai_balance.mjs
//   node web/tests/run_all.mjs antidote     # only files whose name contains "antidote"
//
// Each file runs in its own Node process so one failure does not hide the rest.

import { readdirSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const dir = dirname(fileURLToPath(import.meta.url));
const filters = process.argv.slice(2).map((arg) => arg.toLowerCase());
const files = readdirSync(dir)
  .filter((name) => name.endsWith('.mjs') && name !== 'run_all.mjs')
  .filter((name) => filters.length === 0 || filters.some((bit) => name.toLowerCase().includes(bit)))
  .sort();

if (files.length === 0) {
  console.log('No browser test files matched.');
  process.exit(1);
}

let failed = 0;
const started = Date.now();
for (const file of files) {
  const t0 = Date.now();
  const result = spawnSync(process.execPath, [join(dir, file)], { encoding: 'utf8' });
  const ms = Date.now() - t0;
  const output = `${result.stdout || ''}${result.stderr || ''}`.trim();
  const lastLine = output.split('\n').filter(Boolean).pop() || '';
  if (result.status === 0) {
    console.log(`PASS ${file} (${ms} ms) — ${lastLine}`);
  } else {
    failed++;
    console.log(`FAIL ${file} (${ms} ms)`);
    if (output) console.log(output);
  }
}

const seconds = ((Date.now() - started) / 1000).toFixed(1);
console.log(`\n${files.length - failed}/${files.length} browser engine test files passed in ${seconds} s`);
process.exit(failed ? 1 : 0);
