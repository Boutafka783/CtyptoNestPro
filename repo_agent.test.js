'use strict';
// تشغيل:  node --test repo_agent.test.js     (لا يحتاج شبكة ولا مفاتيح: يستخدم خادم Anthropic وهمياً محلياً)
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const http = require('http');
const { registerRepoAgent, LocalSource, RepoTools, runAgent, normalizePath, redact } = require('./repo_agent');

function makeRepo() {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'repo-agent-'));
    const w = (p, c) => { fs.mkdirSync(path.dirname(path.join(root, p)), { recursive: true }); fs.writeFileSync(path.join(root, p), c); };
    w('index.js', ['const express = require("express");', 'function charge(user) {', '  return user.credits - 1;', '}', "app.post('/api/ai/chat', async (req, res) => {", '  res.json({ ok: true });', '});', ''].join('\n'));
    w('big.py', Array.from({ length: 5000 }, (_, i) => (i === 4321 ? 'def needle_function():' : `x${i} = ${i}`)).join('\n'));
    w('long.js', 'const a = "' + 'x'.repeat(5000) + '";\n');
    w('.env', 'API_KEY=supersecretvalue123456\n');
    w('keys/server.pem', '-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----\n');
    w('config.js', 'const apiKey = "AIzaSyA1234567890abcdefghijklmnopqrstuv";\nconst token = "abcdefghijklmnop1234";\n');
    w('bin.dat', Buffer.from([1, 2, 0, 3]).toString('latin1'));
    w('node_modules/x/index.js', 'module.exports = 1;');
    fs.writeFileSync(path.join(root, 'logo.png'), Buffer.from([137, 80, 78, 71]));
    const outside = fs.mkdtempSync(path.join(os.tmpdir(), 'outside-'));
    fs.writeFileSync(path.join(outside, 'secret.txt'), 'TOP SECRET');
    fs.symlinkSync(path.join(outside, 'secret.txt'), path.join(root, 'link.txt'));
    fs.symlinkSync(outside, path.join(root, 'linkdir'));
    return root;
}

test('normalizePath rejects traversal and junk', () => {
    assert.equal(normalizePath('../etc/passwd'), null);
    assert.equal(normalizePath('a/../b'), null);
    assert.equal(normalizePath('a//b'), null);
    assert.equal(normalizePath('a\0b'), null);
    assert.equal(normalizePath('./src/index.js'), 'src/index.js');
    assert.equal(normalizePath('/src/index.js'), 'src/index.js');
    assert.equal(normalizePath('src\\index.js'), 'src/index.js');
});

test('list_files hides secrets, binaries, node_modules, symlinks', async () => {
    const t = new RepoTools(new LocalSource(makeRepo()));
    const r = await t.run('list_files', {});
    assert.equal(r.isError, false);
    for (const bad of ['.env', 'server.pem', 'logo.png', 'node_modules', 'link.txt', 'linkdir']) assert.ok(!r.text.includes(bad), bad + ' leaked in listing');
    for (const good of ['index.js', 'big.py', 'long.js', 'config.js']) assert.ok(r.text.includes(good));
});

test('read_file: windows, line numbers, continuation hint, long-line cut', async () => {
    const t = new RepoTools(new LocalSource(makeRepo()));
    const r = await t.run('read_file', { path: 'big.py', start_line: 4320, end_line: 4323 });
    assert.match(r.text, /4322\tdef needle_function\(\):/);
    assert.match(r.text, /lines 4320-4323 of 5000; continue with start_line=4324/);
    const d = await t.run('read_file', { path: 'big.py' });             // نافذة افتراضية 300 سطر فقط
    assert.match(d.text, /lines 1-300 of 5000/);
    const l = await t.run('read_file', { path: 'long.js' });
    assert.ok(l.text.length < 600, 'long line must be cut');
    const beyond = await t.run('read_file', { path: 'big.py', start_line: 99999 });
    assert.equal(beyond.isError, true);
});

test('read_file blocks traversal, hidden files, symlinks, binaries', async () => {
    const t = new RepoTools(new LocalSource(makeRepo()));
    for (const p of ['../outside', '.env', 'keys/server.pem', 'link.txt', 'linkdir/secret.txt', 'bin.dat', 'logo.png', 'node_modules/x/index.js', '/etc/passwd']) {
        const r = await t.run('read_file', { path: p });
        assert.equal(r.isError, true, p + ' should be refused');
        assert.ok(!r.text.includes('TOP SECRET') && !r.text.includes('supersecret'));
    }
});

test('secrets inside readable files are redacted', async () => {
    const t = new RepoTools(new LocalSource(makeRepo()));
    const r = await t.run('read_file', { path: 'config.js' });
    assert.ok(!r.text.includes('AIzaSyA1234567890'));
    assert.ok(!r.text.includes('abcdefghijklmnop1234'));
    assert.match(r.text, /REDACTED/);
    assert.equal(redact('plain text stays'), 'plain text stays');
});

test('search_code: plain, regex, scoping, limits, ReDoS guard', async () => {
    const t = new RepoTools(new LocalSource(makeRepo()));
    const a = await t.run('search_code', { pattern: 'NEEDLE_FUNCTION' });                 // غير حساس لحالة الأحرف
    assert.match(a.text, /big\.py:4322: def needle_function/);
    const b = await t.run('search_code', { pattern: "app\\.post\\(['\"]/api", regex: true });
    assert.match(b.text, /index\.js:5:/);
    const c = await t.run('search_code', { pattern: 'x1', path_prefix: 'index' });
    assert.match(c.text, /^0 match/);
    const many = await t.run('search_code', { pattern: 'x', max_results: 5 });
    assert.equal(many.text.split('\n').filter(l => /^\S+:\d+: /.test(l)).length, 5);
    const evil = await t.run('search_code', { pattern: '(a+)+$', regex: true });
    assert.equal(evil.isError, true);
    const bad = await t.run('search_code', { pattern: '([', regex: true });
    assert.equal(bad.isError, true);
});

test('file_outline finds functions and routes with line numbers', async () => {
    const t = new RepoTools(new LocalSource(makeRepo()));
    const r = await t.run('file_outline', { path: 'index.js' });
    assert.match(r.text, /2: function charge\(user\)/);
    assert.match(r.text, /5: app\.post\('\/api\/ai\/chat'/);
    const big = await t.run('file_outline', { path: 'big.py' });
    assert.match(big.text, /4322: def needle_function/);
});

// ---- Mock Anthropic server: يشغّل حلقة tool-use كاملة ----
function mockAnthropic(script) {
    const requests = [];
    const server = http.createServer((req, res) => {
        let raw = '';
        req.on('data', c => raw += c);
        req.on('end', () => {
            requests.push({ headers: req.headers, body: JSON.parse(raw) });
            const out = script[Math.min(requests.length - 1, script.length - 1)];
            res.setHeader('Content-Type', 'application/json');
            res.end(JSON.stringify(out));
        });
    });
    return new Promise(r => server.listen(0, '127.0.0.1', () => r({ server, requests, url: `http://127.0.0.1:${server.address().port}/v1/messages` })));
}
const toolUse = (id, name, input) => ({ stop_reason: 'tool_use', usage: { input_tokens: 100, output_tokens: 20 }, content: [{ type: 'text', text: 'thinking' }, { type: 'tool_use', id, name, input }] });
const finalAnswer = text => ({ stop_reason: 'end_turn', usage: { input_tokens: 300, output_tokens: 50 }, content: [{ type: 'text', text }] });

test('agent loop: search → read → answer; tool_result matches tool_use id', async () => {
    const m = await mockAnthropic([
        toolUse('toolu_1', 'search_code', { pattern: 'needle_function' }),
        toolUse('toolu_2', 'read_file', { path: 'big.py', start_line: 4322, end_line: 4322 }),
        finalAnswer('الدالة في big.py:4322')
    ]);
    try {
        const tools = new RepoTools(new LocalSource(makeRepo()));
        const out = await runAgent({ tools, apiKey: 'test-key', model: 'claude-sonnet-5-5', messages: [{ role: 'user', content: 'أين الدالة؟' }], apiUrl: m.url });
        assert.equal(out.text, 'الدالة في big.py:4322');
        assert.equal(out.rounds, 3);
        assert.deepEqual(out.steps.map(s => s.tool), ['search_code', 'read_file']);
        assert.deepEqual(out.usage, { input: 500, output: 90 });
        const r2 = m.requests[1].body.messages;                      // الجولة الثانية: user, assistant(tool_use), user(tool_result)
        assert.equal(r2.length, 3);
        assert.equal(r2[1].role, 'assistant');
        assert.equal(r2[2].role, 'user');
        assert.equal(r2[2].content[0].type, 'tool_result');
        assert.equal(r2[2].content[0].tool_use_id, 'toolu_1');
        assert.match(r2[2].content[0].content, /big\.py:4322/);
        assert.equal(m.requests[0].headers['x-api-key'], 'test-key');
        assert.equal(m.requests[0].body.tools.length, 4);
        assert.ok(m.requests[0].body.system[0].cache_control);       // prompt caching
    } finally { m.server.close(); }
});

test('agent loop: unknown tool / bad input returns is_error, loop continues; max rounds forces tool_choice none', async () => {
    const m = await mockAnthropic([
        toolUse('t1', 'delete_everything', {}),
        toolUse('t2', 'read_file', { path: '.env' }),
        toolUse('t3', 'list_files', {}),
        finalAnswer('done')
    ]);
    try {
        const tools = new RepoTools(new LocalSource(makeRepo()));
        const out = await runAgent({ tools, apiKey: 'k', model: 'm', messages: [{ role: 'user', content: 'x' }], apiUrl: m.url, maxRounds: 3 });
        const second = m.requests[1].body.messages[2].content[0];
        assert.equal(second.is_error, true);
        assert.match(second.content, /unknown tool/);
        const third = m.requests[2].body.messages[4].content[0];
        assert.equal(third.is_error, true);                          // .env محجوب
        assert.deepEqual(m.requests[2].body.tool_choice, { type: 'none' });   // الجولة الأخيرة بلا أدوات
        assert.ok(out.steps.length >= 2);
    } finally { m.server.close(); }
});

test('agent loop: every tool_use gets a tool_result even beyond the per-turn cap', async () => {
    const many = { stop_reason: 'tool_use', usage: {}, content: Array.from({ length: 8 }, (_, i) => ({ type: 'tool_use', id: 'u' + i, name: 'list_files', input: {} })) };
    const m = await mockAnthropic([many, finalAnswer('ok')]);
    try {
        const tools = new RepoTools(new LocalSource(makeRepo()));
        await runAgent({ tools, apiKey: 'k', model: 'm', messages: [{ role: 'user', content: 'x' }], apiUrl: m.url });
        const results = m.requests[1].body.messages[2].content;
        assert.equal(results.length, 8);
        assert.deepEqual(results.map(r => r.tool_use_id), Array.from({ length: 8 }, (_, i) => 'u' + i));
        assert.equal(results[7].is_error, true);
    } finally { m.server.close(); }
});

// ---- Route: auth, validation, end-to-end ----
function fakeApp() {
    const routes = {};
    return { routes, get: (p, h) => { routes['GET ' + p] = h; }, post: (p, h) => { routes['POST ' + p] = h; } };
}
function call(handler, { auth, body, ip = '1.2.3.4' } = {}) {
    return new Promise(resolve => {
        const res = { statusCode: 200, headers: {}, set(k, v) { this.headers[k] = v; return this; }, status(c) { this.statusCode = c; return this; }, json(o) { this.body = o; resolve(res); return this; } };
        const req = { ip, body, get: h => (h.toLowerCase() === 'authorization' ? auth : undefined) };
        handler(req, res);
    });
}
const quiet = { log() {}, warn() {} };

test('route: disabled without token / key / source', () => {
    const app = fakeApp();
    assert.equal(registerRepoAgent(app, { apiKey: 'k', env: {}, logger: quiet }), null);
    assert.equal(registerRepoAgent(app, { apiKey: '', env: { REPO_AGENT_TOKEN: 't', REPO_AGENT_LOCAL_DIR: makeRepo() }, logger: quiet }), null);
    assert.equal(registerRepoAgent(app, { apiKey: 'k', env: { REPO_AGENT_TOKEN: 't' }, logger: quiet }), null);
    assert.deepEqual(Object.keys(app.routes), []);
});

test('route: auth, validation, success, daily cap', async () => {
    const m = await mockAnthropic([toolUse('a', 'list_files', {}), finalAnswer('تم')]);
    try {
        const app = fakeApp();
        registerRepoAgent(app, { apiKey: 'k', logger: quiet, env: { REPO_AGENT_TOKEN: 'secret-token', REPO_AGENT_LOCAL_DIR: makeRepo(), REPO_AGENT_API_URL: m.url, REPO_AGENT_DAILY_TOKENS: '900' } });
        const ask = app.routes['POST /api/repo-agent/ask'];

        assert.equal((await call(ask, { body: { prompt: 'hi' } })).statusCode, 401);
        assert.equal((await call(ask, { auth: 'Bearer wrong', body: { prompt: 'hi' } })).statusCode, 401);
        assert.equal((await call(ask, { auth: 'Bearer secret-token', body: {} })).statusCode, 400);
        assert.equal((await call(ask, { auth: 'Bearer secret-token', body: { messages: [{ role: 'assistant', content: 'x' }] } })).statusCode, 400);

        const ok = await call(ask, { auth: 'Bearer secret-token', body: { prompt: 'راجع المستودع' } });
        assert.equal(ok.statusCode, 200);
        assert.equal(ok.body.ok, true);
        assert.equal(ok.body.text, 'تم');
        assert.equal(ok.body.steps[0].tool, 'list_files');
        assert.equal(ok.headers['Cache-Control'], 'no-store');

        const status = await call(app.routes['GET /api/repo-agent/status'], { auth: 'Bearer secret-token' });
        assert.equal(status.body.source, 'local');
        assert.ok(status.body.files >= 4);

        // كل طلب ناجح يستهلك 470 توكن: بعد الأول 470، بعد الثاني 940 ≥ 900 فيُرفض الثالث
        m.requests.length = 0;
        await call(ask, { auth: 'Bearer secret-token', body: { prompt: 'again' }, ip: '9.9.9.9' });
        const capped = await call(ask, { auth: 'Bearer secret-token', body: { prompt: 'again' }, ip: '8.8.8.8' });
        assert.equal(capped.statusCode, 429);
    } finally { m.server.close(); }
});

test('route: repeated bad tokens get throttled', async () => {
    const app = fakeApp();
    registerRepoAgent(app, { apiKey: 'k', logger: quiet, env: { REPO_AGENT_TOKEN: 't', REPO_AGENT_LOCAL_DIR: makeRepo() } });
    const ask = app.routes['POST /api/repo-agent/ask'];
    let last;
    for (let i = 0; i < 12; i++) last = await call(ask, { auth: 'Bearer nope', body: { prompt: 'x' }, ip: '5.5.5.5' });
    assert.equal(last.statusCode, 429);
});

// ════════════════════════════════════════════════════════════════════════════
// SSE: خادم Anthropic وهمي يبث أحداثاً حقيقية بالصيغة الرسمية، مقطّعة عند حدود عشوائية للبايتات
// ════════════════════════════════════════════════════════════════════════════
const { readAnthropicStream } = require('./repo_agent');

function anthropicSse(turn) {            // turn: { texts?: string[], tool?: {id,name,input}, stop, usage }
    const ev = (name, data) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
    let s = ev('message_start', { type: 'message_start', message: { id: 'm', usage: { input_tokens: turn.usage?.input || 100, output_tokens: 1 } } });
    let idx = 0;
    if (turn.empty) { s += ev('content_block_start', { type: 'content_block_start', index: idx, content_block: { type: 'text', text: '' } }); s += ev('content_block_stop', { type: 'content_block_stop', index: idx++ }); }
    if (turn.texts) {
        s += ev('content_block_start', { type: 'content_block_start', index: idx, content_block: { type: 'text', text: '' } });
        for (const t of turn.texts) s += ev('content_block_delta', { type: 'content_block_delta', index: idx, delta: { type: 'text_delta', text: t } });
        s += ev('content_block_stop', { type: 'content_block_stop', index: idx++ });
    }
    if (turn.tool) {
        s += ev('content_block_start', { type: 'content_block_start', index: idx, content_block: { type: 'tool_use', id: turn.tool.id, name: turn.tool.name, input: {} } });
        const j = JSON.stringify(turn.tool.input); const third = Math.ceil(j.length / 3);
        for (let i = 0; i < j.length; i += third) s += ev('content_block_delta', { type: 'content_block_delta', index: idx, delta: { type: 'input_json_delta', partial_json: j.slice(i, i + third) } });
        s += ev('content_block_stop', { type: 'content_block_stop', index: idx++ });
    }
    s += ev('message_delta', { type: 'message_delta', delta: { stop_reason: turn.stop }, usage: { output_tokens: turn.usage?.output || 20 } });
    s += ev('message_stop', { type: 'message_stop' });
    return s;
}
function writeFragmented(res, text) {    // قطع عشوائي للبايتات (قد يقع داخل حرف عربي من 2 بايت)
    const buf = Buffer.from(text, 'utf8'); let i = 0;
    const next = () => { if (i >= buf.length) return res.end(); const n = 1 + Math.floor(Math.random() * 23); res.write(buf.subarray(i, i + n)); i += n; setImmediate(next); };
    res.writeHead(200, { 'Content-Type': 'text/event-stream' }); next();
}
function mockAnthropicSse(turns, { hang = false, onClose } = {}) {
    const requests = [];
    const server = http.createServer((req, res) => {
        let raw = ''; req.on('data', c => raw += c);
        req.on('end', () => {
            const body = JSON.parse(raw); requests.push({ headers: req.headers, body });
            res.on('close', () => { if (onClose) onClose(); });
            if (hang) { res.writeHead(200, { 'Content-Type': 'text/event-stream' }); res.write('event: ping\ndata: {"type":"ping"}\n\n'); return; }   // لا ينتهي أبداً
            writeFragmented(res, anthropicSse(turns[Math.min(requests.length - 1, turns.length - 1)]));
        });
    });
    return new Promise(r => server.listen(0, '127.0.0.1', () => r({ server, requests, url: `http://127.0.0.1:${server.address().port}/v1/messages` })));
}

test('readAnthropicStream: UTF-8 split across chunks, partial tool JSON, empty text blocks dropped', async () => {
    const payload = anthropicSse({ empty: true, texts: ['مرحباً ', 'بالعالم 🌍'], tool: { id: 'tu1', name: 'read_file', input: { path: 'index.js', start_line: 5 } }, stop: 'tool_use', usage: { input: 111, output: 22 } });
    const bytes = Buffer.from(payload, 'utf8');
    const parts = []; for (let i = 0; i < bytes.length; i += 5) parts.push(bytes.subarray(i, i + 5));   // 5 بايت: يقطع الحروف متعددة البايت
    const res = { body: new ReadableStream({ start(c) { for (const p of parts) c.enqueue(new Uint8Array(p)); c.close(); } }) };
    const seen = [];
    const out = await readAnthropicStream(res, d => seen.push(d));
    assert.deepEqual(seen, ['مرحباً ', 'بالعالم 🌍']);
    assert.equal(out.stop_reason, 'tool_use');
    assert.equal(out.content.length, 2);                              // الكتلة النصية الفارغة حُذفت
    assert.equal(out.content[0].text, 'مرحباً بالعالم 🌍');
    assert.deepEqual(out.content[1], { type: 'tool_use', id: 'tu1', name: 'read_file', input: { path: 'index.js', start_line: 5 } });
    assert.equal(out.usage.input_tokens, 111);
    assert.equal(out.usage.output_tokens, 22);
});

test('readAnthropicStream: stream error event rejects', async () => {
    const res = { body: new ReadableStream({ start(c) { c.enqueue(new TextEncoder().encode('event: error\ndata: {"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}\n\n')); c.close(); } }) };
    await assert.rejects(() => readAnthropicStream(res), /Overloaded/);
});

test('runAgent stream: events in order, same result as non-stream', async () => {
    const turns = [
        { texts: ['سأبحث ', 'أولاً'], tool: { id: 'toolu_a', name: 'search_code', input: { pattern: 'needle_function' } }, stop: 'tool_use', usage: { input: 100, output: 20 } },
        { texts: ['الدالة في ', 'big.py:4322'], stop: 'end_turn', usage: { input: 300, output: 50 } }
    ];
    const m = await mockAnthropicSse(turns);
    try {
        const tools = new RepoTools(new LocalSource(makeRepo()));
        const events = [];
        const out = await runAgent({ tools, apiKey: 'k', model: 'm', messages: [{ role: 'user', content: 'x' }], apiUrl: m.url, stream: true, onEvent: e => events.push(e) });
        assert.equal(out.text, 'الدالة في big.py:4322');
        assert.deepEqual(out.usage, { input: 400, output: 70 });
        assert.equal(m.requests[0].body.stream, true);
        const kinds = events.map(e => e.type);
        assert.deepEqual(kinds, ['round', 'text', 'text', 'tool', 'tool_result', 'round', 'text', 'text']);
        assert.equal(events[3].name, 'search_code');
        assert.equal(events[4].ok, true);
        // الجولة الثانية تلقت tool_result بنفس المعرّف
        const second = m.requests[1].body.messages;
        assert.equal(second[2].content[0].tool_use_id, 'toolu_a');
        assert.equal(second[1].content[1].input.pattern, 'needle_function');   // إدخال الأداة أُعيد تجميعه من أجزاء JSON
    } finally { m.server.close(); }
});

// ---- مسار /stream عبر خادم HTTP حقيقي (بديل خفيف لـ express: نفس الواجهة التي تستعملها الوحدة) ----
function startExpressLike(registerFn) {
    const routes = {};
    const app = { get: (p, h) => { routes['GET ' + p] = h; }, post: (p, h) => { routes['POST ' + p] = h; } };
    registerFn(app);
    const server = http.createServer((req, res) => {
        let raw = ''; req.on('data', c => raw += c);
        req.on('end', () => {
            try { req.body = raw ? JSON.parse(raw) : {}; } catch (_) { req.body = {}; }
            req.get = h => req.headers[h.toLowerCase()]; req.ip = req.socket.remoteAddress;
            res.set = (k, v) => { res.setHeader(k, v); return res; };
            res.status = c => { res.statusCode = c; return res; };
            res.json = o => { res.setHeader('Content-Type', 'application/json'); res.end(JSON.stringify(o)); return res; };
            const h = routes[`${req.method} ${req.url}`];
            if (!h) { res.statusCode = 404; return res.end(); }
            h(req, res);
        });
    });
    return new Promise(r => server.listen(0, '127.0.0.1', () => r({ server, base: `http://127.0.0.1:${server.address().port}` })));
}
async function readSse(res) {            // يحلل رد SSE إلى [{event, data}]
    const out = []; const dec = new TextDecoder(); let buf = '';
    for await (const chunk of res.body) {
        buf += dec.decode(chunk, { stream: true });
        let i; while ((i = buf.indexOf('\n\n')) >= 0) {
            const block = buf.slice(0, i); buf = buf.slice(i + 2);
            if (block.startsWith(':')) continue;
            const ev = /^event: (.+)$/m.exec(block), data = /^data: (.+)$/m.exec(block);
            if (ev && data) out.push({ event: ev[1], data: JSON.parse(data[1]) });
        }
    }
    return out;
}

test('route /stream over real HTTP: SSE headers, events, done; 401 without token stays JSON', async () => {
    const m = await mockAnthropicSse([
        { texts: ['أبحث…'], tool: { id: 'toolu_s', name: 'list_files', input: {} }, stop: 'tool_use' },
        { texts: ['انتهيت'], stop: 'end_turn' }
    ]);
    const srv = await startExpressLike(app => registerRepoAgent(app, { apiKey: 'k', logger: quiet, env: { REPO_AGENT_TOKEN: 'tok', REPO_AGENT_LOCAL_DIR: makeRepo(), REPO_AGENT_API_URL: m.url } }));
    try {
        const noAuth = await fetch(srv.base + '/api/repo-agent/stream', { method: 'POST', body: '{"prompt":"x"}' });
        assert.equal(noAuth.status, 401);
        assert.match(noAuth.headers.get('content-type'), /json/);

        const bad = await fetch(srv.base + '/api/repo-agent/stream', { method: 'POST', headers: { Authorization: 'Bearer tok' }, body: '{}' });
        assert.equal(bad.status, 400);                                  // الخطأ قبل فتح البث يبقى JSON

        const res = await fetch(srv.base + '/api/repo-agent/stream', { method: 'POST', headers: { Authorization: 'Bearer tok', 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt: 'راجع' }) });
        assert.equal(res.status, 200);
        assert.match(res.headers.get('content-type'), /text\/event-stream/);
        assert.match(res.headers.get('cache-control'), /no-cache/);
        assert.equal(res.headers.get('x-accel-buffering'), 'no');
        const events = await readSse(res);
        assert.deepEqual(events.map(e => e.event), ['round', 'text', 'tool', 'tool_result', 'round', 'text', 'done']);
        const done = events[events.length - 1].data;
        assert.equal(done.ok, true);
        assert.equal(done.text, 'انتهيت');
        assert.equal(done.steps[0].tool, 'list_files');
        assert.equal(events[1].data.delta, 'أبحث…');
    } finally { srv.server.close(); m.server.close(); }
});

test('route /stream: upstream stream error becomes an SSE error event', async () => {
    const upstream = http.createServer((req, res) => {
        req.resume(); req.on('end', () => { res.writeHead(200, { 'Content-Type': 'text/event-stream' }); res.end('event: error\ndata: {"type":"error","error":{"type":"overloaded_error","message":"Overloaded"}}\n\n'); });
    });
    await new Promise(r => upstream.listen(0, '127.0.0.1', r));
    const url = `http://127.0.0.1:${upstream.address().port}/v1/messages`;
    const srv = await startExpressLike(app => registerRepoAgent(app, { apiKey: 'k', logger: quiet, env: { REPO_AGENT_TOKEN: 'tok', REPO_AGENT_LOCAL_DIR: makeRepo(), REPO_AGENT_API_URL: url } }));
    try {
        const res = await fetch(srv.base + '/api/repo-agent/stream', { method: 'POST', headers: { Authorization: 'Bearer tok' }, body: '{"prompt":"x"}' });
        const events = await readSse(res);
        const last = events[events.length - 1];
        assert.equal(last.event, 'error');
        assert.match(last.data.message, /Overloaded/);
    } finally { srv.server.close(); upstream.close(); }
});

test('route /stream: client disconnect aborts the upstream request (no wasted tokens)', async () => {
    let upstreamClosed; const closedP = new Promise(r => { upstreamClosed = r; });
    const m = await mockAnthropicSse([], { hang: true, onClose: () => upstreamClosed(true) });
    const srv = await startExpressLike(app => registerRepoAgent(app, { apiKey: 'k', logger: quiet, env: { REPO_AGENT_TOKEN: 'tok', REPO_AGENT_LOCAL_DIR: makeRepo(), REPO_AGENT_API_URL: m.url } }));
    try {
        const ctl = new AbortController();
        const res = await fetch(srv.base + '/api/repo-agent/stream', { method: 'POST', headers: { Authorization: 'Bearer tok' }, body: '{"prompt":"x"}', signal: ctl.signal });
        const reader = res.body.getReader();
        await reader.read();                                            // وصل أول حدث (round)
        ctl.abort();                                                    // المستخدم أغلق الشاشة
        const closed = await Promise.race([closedP, new Promise(r => setTimeout(() => r(false), 3000))]);
        assert.equal(closed, true, 'upstream connection should be closed after the client left');
    } finally { srv.server.close(); m.server.closeAllConnections?.(); m.server.close(); }
});
