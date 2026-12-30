// Runs the gate's real program (gate.bin, an x86-64 Linux executable compiled from Rattle) inside runner.wasm,
// a small x86-64 machine written in Blood. Every answer on the page comes out of that program.
const START = 'budget 10000\ncap 6000\npayee 1\npayee 2\npayee 3\nlock\n', SIZE = 24 << 20;
let ready = (async () => {
  const get = async name => { const r = await fetch(new URL(name, location.href)); if (!r.ok) throw Error(name + ' ' + r.status); return r.arrayBuffer() };
  const [wasm, gate] = await Promise.all([get('runner.wasm'), get('gate.bin')]);
  const { instance: { exports } } = await WebAssembly.instantiate(wasm); exports.__wasm_call_ctors?.();
  const sum = await crypto.subtle?.digest('SHA-256', gate);
  return { e: exports, gate: new Uint8Array(gate), real: true, wave: 1000, size: gate.byteLength, sum: sum ? [...new Uint8Array(sum)].map(b => b.toString(16).padStart(2, '0')).join('') : '' };
})();
function run({ e, gate }, lines){
  const input = new TextEncoder().encode(START + lines), room = input.length * 6 + 65536, sizes = [gate.length, SIZE, input.length, room, 40], at = sizes.map(n => e.blood_alloc(n, 16) >>> 0);
  if (at.includes(0)) throw Error('not enough memory');
  const all = new Uint8Array(e.memory.buffer); all.set(gate, at[0]); all.fill(0, at[1], at[1] + SIZE); all.set(input, at[2]);
  const code = e.runner_run(at[0], gate.length, at[1], SIZE, at[2], input.length, at[3], room, at[4], 5, 40000000000n), r = [...new BigUint64Array(e.memory.buffer, at[4], 5)].map(Number);
  const out = new TextDecoder().decode(new Uint8Array(e.memory.buffer, at[3], r[1])); at.forEach((p, i) => e.blood_free(p, sizes[i]));
  if (code) throw Error('the gate stopped, code ' + code);
  return { out: out.split('\n').slice(6, -1), steps: r[2] };
}
function storm(m, count, seed){
  const rnd = n => (seed = (seed * 1103515245 + 12345) % 2147483648) % n, big = () => String(BigInt(rnd(2 ** 31)) * BigInt(rnd(2 ** 31)) * 5n); let lines = '';
  for (let i = 0; i < count; i++){ const k = rnd(20);
    lines += k === 0 ? `budget ${big()}\n` : k === 1 ? `payee ${rnd(9)}\n` : k === 2 ? `pay ${rnd(4)} -${rnd(9000)} 7\n` : k === 3 ? `pay ${rnd(4)} ${big()}${big()} 8\n` : `pay ${rnd(6)} ${k < 6 ? big() : rnd(k < 10 ? 20000 : 900)} ${rnd(4000)}\n` }
  const { out, steps } = run(m, lines); let paid = 0, sum = 0, over = 0;   // added up here, apart from the gate
  for (const line of out) if (line.startsWith('yes ')){ paid++; sum += +line.split(' ')[2]; if (sum > 10000) over++ }
  return { asked: out.length, paid, sum, over, steps };
}
onmessage = async ({ data }) => {
  try { const m = await ready; postMessage({ id: data.id, value: data.storm ? storm(m, data.storm, data.seed) : data.lines == null ? { real: m.real, wave: m.wave, size: m.size, sum: m.sum } : run(m, data.lines) }) }
  catch (e){ postMessage({ id: data.id, error: String(e.message ?? e) }) }
};
