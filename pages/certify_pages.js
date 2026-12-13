// Certify Westmarra Pages through the UI (no API for Page certification as of 2026-12-03).
// Usage: python3 pages/prepare_certify.py  (uploads the Page list and writes output/certify_pages.js with your catalog and
// workspace id filled in). Open any Page in a logged-in browser tab, paste output/certify_pages.js into DevTools,
// then call `await __wmiRun(0, 45)`, `(45, 90)`, `(90, 135)`.
// Idempotent: Pages that already show the certified icon are skipped. Keep batches <= 45 (protocol timeout).
(async () => {
  window.__wmiItems = await (await fetch('/ajax-api/2.0/fs/files/Volumes/__CATALOG__/wmi_ref/media/diagrams/_cert_items.json')).json();
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  window.__wmiCertify = async function (id, title) {
    history.pushState({}, '', `/discover/pages/${id}?o=__WORKSPACE_ID__`);
    window.dispatchEvent(new PopStateEvent('popstate'));
    let ok = false;
    for (let i = 0; i < 40; i++) { const h = document.querySelector('main h2'); if (h && h.innerText.trim() === title) { ok = true; break; } await sleep(300); }
    if (!ok) return 'title-timeout';
    await sleep(1200);
    const h = document.querySelector('main h2');
    if (h.parentElement.parentElement.innerHTML.includes('certified-status-icon')) return 'already';
    let b = null;
    for (let i = 0; i < 10 && !b; i++) { b = document.querySelector('main button[aria-label="More actions"]'); if (!b) await sleep(300); }
    if (!b) return 'no-kebab';
    b.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true})); b.dispatchEvent(new MouseEvent('mousedown', {bubbles: true})); b.dispatchEvent(new PointerEvent('pointerup', {bubbles: true})); b.click();
    let it = null;
    for (let i = 0; i < 15 && !it; i++) { await sleep(200); it = Array.from(document.querySelectorAll('[role="menuitem"]')).find(m => m.innerText.trim() === 'Assign certification'); }
    if (!it) return 'no-menuitem';
    it.click();
    let d = null;
    for (let i = 0; i < 15 && !d; i++) { await sleep(200); d = document.querySelector('[role="dialog"]'); }
    if (!d || !d.innerText.includes('Assign certification')) return 'no-dialog';
    Array.from(d.querySelectorAll('button[role="radio"]')).find(x => x.innerText.startsWith('Certified')).click();
    await sleep(300);
    Array.from(d.querySelectorAll('button')).find(x => x.innerText.trim() === 'Save').click();
    for (let i = 0; i < 20; i++) { await sleep(250); if (!document.querySelector('[role="dialog"]')) break; }
    return 'certified';
  };
  window.__wmiRun = async function (a, b) {
    const out = {};
    for (const [id, title] of window.__wmiItems.slice(a, b)) { try { out[title] = await window.__wmiCertify(id, title); } catch (e) { out[title] = 'err:' + e.message; } }
    const counts = {}; Object.values(out).forEach(v => counts[v] = (counts[v] || 0) + 1);
    return {counts, bad: Object.entries(out).filter(([k, v]) => !['certified', 'already'].includes(v))};
  };
})();
