// 툴박스(전체·쉬움 × 한/영)의 블록마다 기본값 그대로 파이썬을 만들어 JSON 으로 남긴다. blocks_check.py 가 부른다
//   node blocks_dump.js <IDE 주소> <out.json> [예제 폴더]
const { chromium } = require('playwright');
const fs = require('fs');
const [URL, OUT, EXDIR] = process.argv.slice(2);
(async () => {
  const b = await chromium.launch({ args: ['--no-proxy-server'] });
  const p = await b.newPage({ viewport: { width: 1366, height: 768 } });
  const errs = []; p.on('pageerror', (e) => errs.push(String(e)));
  await p.goto(URL); await p.waitForFunction(() => window.Blockly && typeof toolbox_dict !== 'undefined' && window.PiboLevel, null, { timeout: 30000 });
  await p.waitForTimeout(2500);
  const out = { blocks: [], examples: [], errors: errs };
  for (const lg of ['ko', 'en']) {
    await p.evaluate((lg) => { lang = lg; setLanguage(lg); }, lg);
    await p.waitForTimeout(1500);
    const r = await p.evaluate((lg) => {
      const res = [];
      const trees = { all: toolbox_dict[lg], easy: PiboLevel.toolbox() };
      const P = Blockly.Python;
      for (const lv of Object.keys(trees)) {
        const walk = (c, path) => (c.contents || []).forEach((x) => {
          if (x.kind === 'category') walk(x, path.concat([x.name]));
          else if (x.kind === 'category' || x.custom) { /* 동적 분류 */ }
          else if (x.kind === 'block' && x.type) {
            const item = { level: lv, lang: lg, cat: path.join(' > '), type: x.type };
            try {
              const ws = new Blockly.Workspace();
              const flag = ws.newBlock('flag_event');
              const st = JSON.parse(JSON.stringify(x)); delete st.kind; delete st.gap;
              const blk = Blockly.serialization.blocks.append(st, ws);
              item.label = blk.toString();
              if (blk.previousConnection && blk.type !== 'flag_event') flag.nextConnection.connect(blk.previousConnection);
              else if (blk.outputConnection) {
                const w = ws.newBlock('text_print');
                w.getInput('TEXT').connection.connect(blk.outputConnection);
                flag.nextConnection.connect(w.previousConnection);
                item.wrapped = true;
              }
              item.empty_inputs = blk.inputList.filter((i) => i.connection && i.type === 1 && !i.connection.targetBlock()).map((i) => i.name);
              item.code = P.workspaceToCode(ws);
              // 드롭다운 선택지마다(한 칸씩 바꿔 가며) — 한국어 판에서만
              if (lg === 'ko') {
                item.variants = [];
                blk.inputList.forEach((inp) => inp.fieldRow.forEach((f) => {
                  if (!(f instanceof Blockly.FieldDropdown) || !f.name) return;
                  const cur = f.getValue();
                  let opts = []; try { opts = f.getOptions(false); } catch (e) { return; }
                  opts.slice(0, 40).forEach((o) => {
                    if (!Array.isArray(o) || o[1] === cur || typeof o[1] !== 'string') return;
                    try { f.setValue(o[1]); item.variants.push({ field: f.name, value: o[1], label: blk.toString(), code: P.workspaceToCode(ws) }); }
                    catch (e) { item.variants.push({ field: f.name, value: o[1], gen_error: String(e) }); }
                  });
                  try { f.setValue(cur); } catch (e) { /* 무시 */ }
                }));
              }
              ws.dispose();
            } catch (e) { item.gen_error = String(e && e.stack || e); }
            res.push(item);
          }
        });
        walk(trees[lv], []);
      }
      return res;
    }, lg);
    out.blocks.push(...r);
    if (EXDIR) {
      for (const f of fs.readdirSync(EXDIR).filter((n) => n.endsWith('.json')).sort()) {
        const txt = fs.readFileSync(EXDIR + '/' + f, 'utf8');
        const e = await p.evaluate(([txt, lg]) => {
          const ws = new Blockly.Workspace();
          try {
            Blockly.serialization.workspaces.load(JSON.parse(txt), ws);
            ws.getTopBlocks().forEach((b) => { if (b.outputConnection || b.previousConnection) b.setEnabled(false); });   // disable-top-blocks.js 의 isOrphan 과 같게
            return { code: Blockly.Python.workspaceToCode(ws), n: ws.getAllBlocks().length, lang: lg };
          } catch (err) { return { gen_error: String(err && err.stack || err), lang: lg }; } finally { ws.dispose(); }
        }, [txt, lg]);
        e.file = f; out.examples.push(e);
      }
    }
  }
  fs.writeFileSync(OUT, JSON.stringify(out, null, 1));
  await b.close();
})().catch((e) => { console.error(e); process.exit(2); });
