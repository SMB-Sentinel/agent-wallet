// Runs a program under the page's runner and compares it with the same program run by Linux.
import { openSync, closeSync, writeFileSync, mkdtempSync, unlinkSync, rmdirSync, readFileSync } from 'node:fs'; import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
// A regular input file avoids a synchronous pipe deadlock on long sequences.
function native(program, text) {
  const dir = mkdtempSync(join(tmpdir(), 'wallet-'));
  const file = join(dir, 'input');
  writeFileSync(file, text);
  const fd = openSync(file, 'r');
  try {
    const reply = spawnSync(program, [], {stdio:[fd, 'pipe', 'pipe'], timeout:10000});
    if (reply.error) throw reply.error;
    return reply;
  } finally {
    closeSync(fd);
    unlinkSync(file);
    rmdirSync(dir);
  }
}
const [program, wasm = 'page/runner.wasm', rounds = '40'] = process.argv.slice(2);
export async function machine(bytes, elf){
  const { instance: { exports: e } } = await WebAssembly.instantiate(bytes); e.__wasm_call_ctors?.();
  return (text, limit = 1e12) => {
    const input = new TextEncoder().encode(text), size = 24 << 20, room = input.length * 6 + 65536, parts = [elf.length, size, input.length || 1, room, 40], at = parts.map(n => e.blood_alloc(n, 16) >>> 0);
    const all = () => new Uint8Array(e.memory.buffer); all().set(elf, at[0]); all().fill(0, at[1], at[1] + size); all().set(input, at[2]);
    const code = e.runner_run(at[0], elf.length, at[1], size, at[2], input.length, at[3], room, at[4], 5, BigInt(limit)), r = [...new BigUint64Array(e.memory.buffer, at[4], 5)].map(Number);
    const out = new TextDecoder().decode(all().slice(at[3], at[3] + r[1])); at.forEach((p, i) => e.blood_free(p, parts[i])); return { code, steps: r[2], stopped: r[3].toString(16), exit: r[4], out };
  };
}
const elf = readFileSync(program), run = await machine(readFileSync(wasm), elf); let bad = 0, seed = 7; const rnd = n => (seed = (seed * 1103515245 + 12345) % 2147483648) % n, big = () => String(BigInt(rnd(2 ** 31)) * BigInt(rnd(2 ** 31)) * 5n);
for (let k = 0; k < +rounds; k++){
  let text = `budget ${k % 3 ? 10000 : big()}\ncap ${k % 4 ? 6000 : big()}\npayee 1\npayee ${rnd(9)}\npayee ${big()}\n${k % 5 ? 'lock\n' : ''}`;
  for (let i = 0, n = rnd(400); i < n; i++) text += [`pay ${rnd(5)} ${rnd(900)} ${rnd(500)}\n`, `pay 1 ${rnd(9000)} ${big()}\n`, `pay 1 ${big()}${big()} 3\n`, `budget ${rnd(99)}\n`, `pay 1 -${rnd(9)} 2\n`, `payee ${rnd(9)}\n`, '\n', 'x y z\n'][Math.min(7, rnd(20))] ?? '';
  const a = run(text), b = native(program, text); if (a.code || a.out !== b.stdout.toString() || a.exit !== b.status){ if (!bad++) console.log(k, a.code, 'stopped at', a.stopped, 'steps', a.steps, a.out.slice(-80), '|', b.stdout.toString().slice(-80), b.status) }
}
let storm = 'budget 10000\ncap 6000\npayee 1\npayee 2\npayee 3\nlock\n'; for (let i = 0; i < 20000; i++) storm += `pay ${rnd(6)} ${rnd(900)} ${rnd(4000)}\n`; const t = performance.now(), s = run(storm), ms = performance.now() - t;
console.log(bad ? `${bad} runs differ` : `${rounds} runs, all the same as on Linux`, `| 20,000 requests: ${Math.round(ms)} ms, ${(s.steps / 1e6).toFixed(1)}M steps, ${Math.round(s.steps / ms / 1000)}M steps a second`); process.exit(bad ? 1 : 0);
