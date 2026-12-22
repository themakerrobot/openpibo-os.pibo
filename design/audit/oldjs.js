// S13 — 우리 화면 코드가 구형 브라우저 기준(ES2020 문법 — Chrome 88 · Safari 14 · Firefox 78)으로 읽히는지. static_check.py 가 부른다
//   node --expose-internals design/audit/oldjs.js <파일 …>   → 걸린 것마다 한 줄. HTML 은 안에 든 <script> 를 본다
const fs = require('fs');
const acorn = require('internal/deps/acorn/acorn/dist/acorn');
const NEW = /\.(at|findLast|findLastIndex|toSorted|toReversed|toSpliced|groupBy)\(|\bstructuredClone\b|Object\.(hasOwn|groupBy)\b|AbortSignal\.timeout|crypto\.randomUUID|\(\?<[=!]/;
for (const f of process.argv.slice(2)) {
  const src = fs.readFileSync(f, 'utf8');
  const parts = [];
  if (f.endsWith('.html')) {
    for (const m of src.matchAll(/<script(?![^>]*\bsrc=)([^>]*)>([\s\S]*?)<\/script>/g)) {
      if (!/type=["'](?!module|text\/javascript)/.test(m[1])) parts.push([m[2], src.slice(0, m.index).split('\n').length - 1, /module/.test(m[1])]);
    }
  } else parts.push([src, 0, /^\s*(import|export)\s/m.test(src)]);
  for (const [code, base, mod] of parts) {
    const rest = code.split('');
    try {
      acorn.parse(code, { ecmaVersion: 2020, sourceType: mod ? 'module' : 'script', locations: true,
        onComment: (b, t, s, e) => { for (let i = s; i < e; i++) if (rest[i] !== '\n') rest[i] = ' '; } });
    } catch (e) { console.log(`${f}:${base + (e.loc ? e.loc.line : 0)}: ${e.message}`); continue; }
    rest.join('').split('\n').forEach((l, i) => { const m = l.match(NEW); if (m) console.log(`${f}:${base + i + 1}: ${m[0]}`); });
  }
}
