// booting.py 도움말 첫 화면의 언어 넘김(?lang · 쿠키 pibo_lang)을 브라우저로 본다: node boot_docs.js <주소>
const { chromium } = require('playwright');
const U = process.argv[2];
(async () => {
  const b = await chromium.launch({ args: ['--no-proxy-server'] });
  let bad = 0;
  const go = async (name, q, cookie, want) => {
    const ctx = await b.newContext();
    if (cookie) await ctx.addCookies([{ name: 'pibo_lang', value: cookie, url: U }]);
    const p = await ctx.newPage(); const errs = []; p.on('pageerror', (e) => errs.push(String(e)));
    await p.goto(U + '/' + q); await p.waitForURL(/build\//, { timeout: 10000 }).catch(() => {});
    const ok = p.url().includes(want) && !errs.length;
    if (!ok) bad++;
    console.log(`F-BOOT-${name}\t${ok ? 'OK' : 'FAIL'}\t${p.url()} ${errs.join(' / ')}`);
    await ctx.close();
  };
  await go('docs-lang-default', '', null, '/build/html/');
  await go('docs-lang-en', '?lang=en', null, '/build/en/');
  await go('docs-lang-cookie', '', 'en', '/build/en/');
  await go('docs-lang-q-over-cookie', '?lang=ko', 'en', '/build/html/');
  await b.close(); process.exit(bad ? 1 : 0);
})();
