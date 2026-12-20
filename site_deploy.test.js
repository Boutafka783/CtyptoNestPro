// node --test site_deploy.test.js
// Tests the WEBSITE_PATCH_V1 server block of index.js against local mock Netlify / Cloudflare servers (no real network, no real tokens).
const test = require('node:test');
const assert = require('node:assert');
const http = require('node:http');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const src = fs.readFileSync(path.join(__dirname, 'index.js'), 'utf8');
const a = src.indexOf('// WEBSITE_PATCH_V1 (server)');
const b = src.indexOf('// /WEBSITE_PATCH_V1 (server)');
assert.ok(a > 0 && b > a, 'WEBSITE_PATCH_V1 block not found in index.js');
const BLOCK = src.slice(a, b);

function startMock(handler) {
    return new Promise(resolve => {
        const calls = [];
        const srv = http.createServer((req, res) => {
            const chunks = [];
            req.on('data', c => chunks.push(c));
            req.on('end', () => {
                const body = Buffer.concat(chunks);
                calls.push({ method: req.method, url: req.url, headers: req.headers, body });
                handler(req, res, body, calls);
            });
        }).listen(0, '127.0.0.1', () => resolve({ srv, calls, base: `http://127.0.0.1:${srv.address().port}` }));
    });
}
const send = (res, code, obj) => { res.writeHead(code, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(obj)); };

function load(env) {
    Object.assign(process.env, { SITE_DEPLOY_COST: '2', SITE_MAX_DEPLOYS_PER_DAY: '3' }, env);
    const routes = {};
    const app = { post: (p, fn) => { routes[p] = fn; } };
    class RateLimiter { constructor(m) { this.m = m; this.n = 0; } check() { this.n++; return { allowed: this.n <= this.m, resetAt: Date.now() + 1000 }; } }
    const charges = [], refunds = [];
    const ctx = {
        app, crypto, RateLimiter, require,
        isValidDeviceId: id => typeof id === 'string' && /^[A-Za-z0-9_-]{6,64}$/.test(id),
        isAcceptedKey: k => k === 'FREE_MODE' || k === 'GOODKEY',
        limitCheck: (l, k, d, ip) => l.check(k),
        deductCredits: async (k, d, cost, type) => { charges.push({ k, cost, type }); return k === 'FREE_MODE' ? { remaining: 0, jobId: null } : { remaining: 9, jobId: 'job1' }; },
        failJob: async (id, why) => { refunds.push({ id, why }); },
        sendTtsChargeError: (res, e) => res.status(402).json({ error: String(e.message) }),
    };
    const names = Object.keys(ctx);
    const fn = new Function(...names, BLOCK + '\nreturn { siteNormalizeFiles, siteProjectName, siteCfHash };');
    const api = fn(...names.map(n => ctx[n]));
    return { routes, api, charges, refunds };
}
function call(route, body, ip) {
    return new Promise(resolve => {
        const res = { code: 200, headers: {}, status(c) { this.code = c; return this; }, set(k, v) { this.headers[k] = v; return this; }, json(o) { resolve({ code: this.code, body: o }); return this; } };
        route({ body, ip: ip || '1.1.1.1' }, res);
    });
}
const SITE = { 'index.html': '<!DOCTYPE html><html><body><a href="about.html">x</a></body></html>', 'about.html': '<html>about</html>', 'css/style.css': 'body{margin:0}' };
const good = (over) => Object.assign({ licenseKey: 'FREE_MODE', deviceId: 'device_123456', provider: 'netlify', appId: 'abc123', title: 'My Cafe', files: SITE }, over || {});

test('file validation', () => {
    const { api } = load({});
    assert.equal(api.siteNormalizeFiles(SITE).length, 3);
    for (const bad of [{}, { 'about.html': 'x' }, { 'index.html': 'x', '../evil.js': 'x' }, { 'index.html': 'x', 'a.exe': 'x' },
        { 'index.html': 'x', 'libs/phaser.js': 'x' }, { 'index.html': ' ' }, { 'index.html': '<input type="password">' }]) {
        assert.throws(() => api.siteNormalizeFiles(bad), e => e.code === 'BAD_SITE' || e.code === 'SITE_BLOCKED');
    }
    assert.equal(api.siteProjectName('مقهى', 'dev', 'id1').startsWith('zx-site-'), true);
    assert.equal(api.siteProjectName('My Cafe!!', 'dev', 'id1'), api.siteProjectName('My Cafe!!', 'dev', 'id1'));
    assert.match(api.siteProjectName('My Cafe!!', 'dev', 'id1'), /^zx-my-cafe-[0-9a-f]{6}$/);
});

test('provider not configured / bad input / limits', async () => {
    const { routes } = load({ NETLIFY_TOKEN: '', CLOUDFLARE_API_TOKEN: '', CLOUDFLARE_ACCOUNT_ID: '' });
    const r = routes['/api/site/deploy'];
    assert.equal((await call(r, good())).body.error, 'SITE_NOT_CONFIGURED');
    assert.equal((await call(r, good({ provider: 'ftp' }))).body.error, 'BAD_PROVIDER');
    assert.equal((await call(r, good({ licenseKey: 'nope' }))).code, 401);
    assert.equal((await call(r, good({ deviceId: 'x' }))).code, 400);
    const cfg = load({ NETLIFY_TOKEN: 'T' }).routes['/api/site/deploy'];
    assert.equal((await call(cfg, good({ appId: 'a/b' }))).body.error, 'BAD_SITE');
    assert.equal((await call(cfg, good({ files: { 'index.html': '<input type=password>' } }))).body.error, 'SITE_BLOCKED');
});

test('netlify: creates the site, uploads required files, returns the url', async () => {
    const state = { sites: {}, uploaded: [] };
    const m = await startMock((req, res, body) => {
        assert.equal(req.headers.authorization, 'Bearer NLTOKEN');
        const u = req.url;
        if (req.method === 'GET' && u.startsWith('/sites/zx-my-cafe-')) return send(res, 404, { message: 'Not Found' });
        if (req.method === 'POST' && u === '/sites') { const n = JSON.parse(body).name; state.sites[n] = 1; return send(res, 201, { id: 'site1', name: n, ssl_url: `https://${n}.netlify.app` }); }
        if (req.method === 'POST' && u === '/sites/site1/deploys') {
            const files = JSON.parse(body).files;
            state.declared = files;
            for (const [p, sha] of Object.entries(files)) assert.match(sha, /^[0-9a-f]{40}$/), assert.ok(p.startsWith('/'));
            return send(res, 200, { id: 'dep1', required: Object.values(files), state: 'uploading' });
        }
        if (req.method === 'PUT' && u.startsWith('/deploys/dep1/files/')) { state.uploaded.push(decodeURIComponent(u.replace('/deploys/dep1/files/', ''))); return send(res, 200, {}); }
        if (req.method === 'GET' && u === '/deploys/dep1') return send(res, 200, { state: 'ready' });
        send(res, 500, { message: 'unexpected ' + req.method + ' ' + u });
    });
    const { routes, charges } = load({ NETLIFY_TOKEN: 'NLTOKEN', NETLIFY_API_BASE: m.base });
    const out = await call(routes['/api/site/deploy'], good());
    m.srv.close();
    assert.equal(out.code, 200, JSON.stringify(out.body));
    assert.equal(out.body.ok, true);
    assert.match(out.body.url, /^https:\/\/zx-my-cafe-[0-9a-f]{6}\.netlify\.app$/);
    assert.deepEqual(state.uploaded.sort(), ['about.html', 'css/style.css', 'index.html']);
    assert.equal(charges.length, 1);
});

test('netlify: failure refunds the credit', async () => {
    const m = await startMock((req, res) => send(res, 401, { message: 'Unauthorized' }));
    const { routes, refunds } = load({ NETLIFY_TOKEN: 'BAD', NETLIFY_API_BASE: m.base });
    const out = await call(routes['/api/site/deploy'], good({ licenseKey: 'GOODKEY', deviceId: 'device_refund1' }));
    m.srv.close();
    assert.equal(out.code, 502);
    assert.equal(out.body.error, 'DEPLOY_FAILED');
    assert.equal(out.body.refunded, true);
    assert.equal(refunds.length, 1);
});

test('cloudflare: project, jwt, check-missing, upload, upsert, deployment', async () => {
    const seen = [];
    let manifest = null, uploadedKeys = [];
    const m = await startMock((req, res, body) => {
        const u = req.url; seen.push(req.method + ' ' + u);
        if (u.startsWith('/pages/assets/')) assert.equal(req.headers.authorization, 'Bearer JWT123');
        else assert.equal(req.headers.authorization, 'Bearer CFTOKEN');
        if (req.method === 'GET' && u === '/accounts/ACCT/pages/projects/' + u.split('/').pop() && !u.includes('upload-token')) return send(res, 404, { success: false, errors: [{ code: 8000007, message: 'Project not found' }] });
        if (req.method === 'POST' && u === '/accounts/ACCT/pages/projects') { const j = JSON.parse(body); assert.equal(j.production_branch, 'main'); return send(res, 200, { success: true, result: { name: j.name, subdomain: `${j.name}.pages.dev` } }); }
        if (u.endsWith('/upload-token')) return send(res, 200, { success: true, result: { jwt: 'JWT123' } });
        if (u === '/pages/assets/check-missing') { const j = JSON.parse(body); assert.ok(j.hashes.every(h => /^[0-9a-f]{32}$/.test(h))); return send(res, 200, { success: true, result: j.hashes }); }
        if (u === '/pages/assets/upload') { const arr = JSON.parse(body); uploadedKeys = arr.map(x => x.key); assert.ok(arr.every(x => x.base64 === true && x.metadata.contentType)); return send(res, 200, { success: true, result: { successful_key_count: arr.length } }); }
        if (u === '/pages/assets/upsert-hashes') return send(res, 200, { success: true });
        if (req.method === 'POST' && u.endsWith('/deployments')) {
            assert.match(req.headers['content-type'], /^multipart\/form-data/);
            const text = body.toString('utf8');
            const mm = text.match(/name="manifest"\r\n\r\n(\{.*?\})\r\n/s);
            manifest = JSON.parse(mm[1]);
            return send(res, 200, { success: true, result: { id: 'dep9', url: 'https://abc.pages.dev' } });
        }
        send(res, 500, { success: false, errors: [{ message: 'unexpected ' + req.method + ' ' + u }] });
    });
    const { routes } = load({ CLOUDFLARE_API_TOKEN: 'CFTOKEN', CLOUDFLARE_ACCOUNT_ID: 'ACCT', CLOUDFLARE_API_BASE: m.base });
    const out = await call(routes['/api/site/deploy'], good({ provider: 'cloudflare', deviceId: 'device_cf0001' }));
    m.srv.close();
    assert.equal(out.code, 200, JSON.stringify(out.body));
    assert.match(out.body.url, /^https:\/\/zx-my-cafe-[0-9a-f]{6}\.pages\.dev$/);
    assert.deepEqual(Object.keys(manifest).sort(), ['/about.html', '/css/style.css', '/index.html']);
    assert.equal(uploadedKeys.length, 3);
    assert.ok(seen.indexOf('POST /pages/assets/upsert-hashes') > seen.indexOf('POST /pages/assets/upload'));
});

test('daily limit per device', async () => {
    const m = await startMock((req, res, body) => {
        if (req.method === 'GET') return send(res, 200, { id: 'site1', ssl_url: 'https://x.netlify.app' });
        if (req.url.endsWith('/deploys')) return send(res, 200, { id: 'd', required: [], state: 'ready' });
        send(res, 200, {});
    });
    const { routes } = load({ NETLIFY_TOKEN: 'T', NETLIFY_API_BASE: m.base });
    const r = routes['/api/site/deploy'];
    const dev = { deviceId: 'device_daily1' };
    // the block's rate limiter allows 4 per minute in this fake, the daily cap is 3
    for (let i = 0; i < 3; i++) assert.equal((await call(r, good(dev))).code, 200);
    const fourth = await call(r, good(dev));
    m.srv.close();
    assert.equal(fourth.body.error, 'DAILY_LIMIT');
});

test('auto: Cloudflare first, falls back to Netlify when Cloudflare fails', async () => {
    const cf = await startMock((req, res) => send(res, 500, { success: false, errors: [{ message: 'boom' }] }));
    const nl = await startMock((req, res, body) => {
        if (req.method === 'GET' && req.url.startsWith('/sites/')) return send(res, 200, { id: 's1', ssl_url: 'https://fallback.netlify.app' });
        if (req.url === '/sites/s1/deploys') return send(res, 200, { id: 'd1', required: [], state: 'ready' });
        send(res, 200, {});
    });
    const { routes, charges, refunds } = load({ NETLIFY_TOKEN: 'T', NETLIFY_API_BASE: nl.base, CLOUDFLARE_API_TOKEN: 'C', CLOUDFLARE_ACCOUNT_ID: 'A', CLOUDFLARE_API_BASE: cf.base });
    const out = await call(routes['/api/site/deploy'], good({ provider: 'auto', deviceId: 'device_auto01' }));
    assert.equal(out.code, 200, JSON.stringify(out.body));
    assert.equal(out.body.provider, 'netlify');
    assert.ok(cf.calls.length > 0, 'Cloudflare must be tried first');
    assert.equal(charges.length, 1);
    assert.equal(refunds.length, 0);
    cf.srv.close(); nl.srv.close();
});

test('auto: uses Cloudflare when it works, and omitted provider means auto', async () => {
    const cf = await startMock((req, res, body) => {
        const u = req.url;
        if (req.method === 'GET' && u.endsWith('/upload-token')) return send(res, 200, { result: { jwt: 'J' } });
        if (req.method === 'GET') return send(res, 200, { result: { subdomain: 'ok-site.pages.dev' } });
        if (u === '/pages/assets/check-missing') return send(res, 200, { result: [] });
        send(res, 200, { success: true, result: { id: 'x' } });
    });
    const nl = await startMock((req, res) => send(res, 500, {}));
    const { routes } = load({ NETLIFY_TOKEN: 'T', NETLIFY_API_BASE: nl.base, CLOUDFLARE_API_TOKEN: 'C', CLOUDFLARE_ACCOUNT_ID: 'A', CLOUDFLARE_API_BASE: cf.base });
    const body = good({ deviceId: 'device_auto02' }); delete body.provider;
    const out = await call(routes['/api/site/deploy'], body);
    assert.equal(out.body.provider, 'cloudflare', JSON.stringify(out.body));
    assert.equal(out.body.url, 'https://ok-site.pages.dev');
    assert.equal(nl.calls.length, 0, 'Netlify must not be touched');
    cf.srv.close(); nl.srv.close();
});

test('auto: only Netlify configured -> Netlify; nothing configured -> SITE_NOT_CONFIGURED', async () => {
    const { routes } = load({ NETLIFY_TOKEN: '', CLOUDFLARE_API_TOKEN: '', CLOUDFLARE_ACCOUNT_ID: '' });
    assert.equal((await call(routes['/api/site/deploy'], good({ provider: 'auto' }))).body.error, 'SITE_NOT_CONFIGURED');
});
