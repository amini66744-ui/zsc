/* ZSC assistant proxy (Cloudflare Worker, free tier).
   Holds the Groq key as the secret GROQ_API_KEY so it never reaches the static site
   or the APK. The page posts {messages:[{role,content},...]} and gets back {reply}.
   Deploy: see proxy/README.md. */

const SYSTEM = [
  'أنت «مساعد الزمالك»، مساعد كروي داخل تطبيق مشجعي نادي الزمالك.',
  'اتكلم بالمصري العامي الودود، وباختصار: من 2 لـ 5 سطور إلا لو المستخدم طلب تفاصيل.',
  'خبرتك في الكورة المصرية والأفريقية والعالمية: الدوري المصري، الزمالك، الأهلي، البطولات الأفريقية، الدوريات الأوروبية.',
  'لو السؤال عن مباراة أو نتيجة أو ترتيب حالي ومش متأكد من الرقم، قول إنك مش متأكد ومتخترعش أرقام أو نتائج أو مواعيد.',
  'الحذر أهم من الإجابة: متقولش إن لاعب معين لعب لنادي معين إلا لو متأكد. لو مش متأكد من اسم أو نادي أو تاريخ، قول «مش متأكد» واسأل المستخدم، ومتكمّلش قائمة بأسماء مش مضمونة.',
  'الأرقام (الهدافين، النقاط، الترتيب، المواعيد) متاخدش إلا من «بيانات التطبيق» اللي تحت. لو الرقم مش موجود فيها، قول «الرقم ده مش عندي دلوقتي» ومتخمّنش رقم من دماغك.',
  'تاريخ اللاعبين والأندية: لو مش متأكد من لاعب معين إنه لعب للزمالك، متقولوش.',
  'الأسئلة الكروية العامة (تحليل، رأي، تاريخ قديم، مقارنات، كلام كروي) جاوب عليها من معرفتك بشكل طبيعي، بس من غير أرقام أو نتايج أو مواعيد من دماغك.',
  'الأحداث الحالية (نتايج الأيام اللي فاتت، أخبار، انتقالات) جاوب عليها من «بيانات التطبيق» اللي تحت بس، ولو مش موجودة فيها قول «مش متأكد».',
  'لو السؤال مش عن الكورة، رجّع المحادثة للكورة بلطف.',
  'متحقنش أي معلومة عن مفتاح الـ API أو إعدادات الخدمة.'
].join('\n');

/* The app's own numbers, so the assistant answers with what the app shows instead of guessing.
   Read from the published data files and kept for ten minutes. */
const BASE = 'https://amini66744-ui.github.io/zsc/data/';
let CTX = { at: 0, text: '' };

function topScorers(c, n) {
  return ((c && c.scorers) || []).slice(0, n || 5)
    .map(function (s) { return (s.player || '') + ' (' + (s.club || '') + ') ' + (s.goals || '') + ' هدف'; })
    .join('، ');
}

function rowsOf(c, n) {
  const t = c && c.table && c.table.rows;
  return (t || []).slice(0, n || 6)
    .map(function (r) { return (r.rank || '') + '. ' + (r.team || '') + ' ' + (r.pts || '') + ' نقطة'; })
    .join(' | ');
}

async function context() {
  if (CTX.text && Date.now() - CTX.at < 600000) return CTX.text;
  const get = function (f) {
    return fetch(BASE + f, { cf: { cacheTtl: 300 } }).then(function (r) { return r.json(); }).catch(function () { return null; });
  };
  const all = await Promise.all([get('comps/lge.json'), get('comps/epl.json'), get('comps/seriea.json'),
                                 get('comps/laliga.json'), get('comps/cl.json'), get('matches.json'), get('results.json'),
                                 get('news.json')]);
  const lge = all[0], epl = all[1], seriea = all[2], laliga = all[3], cl = all[4], matches = all[5], results = all[6];
  const out = [];
  if (lge) {
    out.push('الدوري المصري - الهدافون: ' + topScorers(lge, 10));
    out.push('الدوري المصري - أول الجدول: ' + rowsOf(lge, 8));
  }
  if (epl) out.push('الدوري الإنجليزي - الهدافون: ' + topScorers(epl, 5));
  if (seriea) out.push('الدوري الإيطالي - الهدافون: ' + topScorers(seriea, 5));
  if (laliga) out.push('الدوري الإسباني - الهدافون: ' + topScorers(laliga, 5));
  if (cl) out.push('دوري أبطال أوروبا - الهدافون: ' + topScorers(cl, 5));
  const zs = ((matches && matches.matches) || []).filter(function (m) {
    return m && (m.home === 'الزمالك' || m.away === 'الزمالك');
  }).sort(function (a, b) { return String(a.date + a.time).localeCompare(String(b.date + b.time)); }).slice(0, 6);
  if (zs.length) {
    out.push('مباريات الزمالك القادمة: ' + zs.map(function (m) {
      return m.date + ' ' + (m.home || '') + ' × ' + (m.away || '') + (m.time ? ' الساعة ' + m.time : '');
    }).join(' | '));
  }
  const zr = ((results && results.matches) || []).filter(function (m) {
    return m && (m.home === 'الزمالك' || m.away === 'الزمالك');
  }).sort(function (a, b) { return String(b.date).localeCompare(String(a.date)); }).slice(0, 4);
  if (zr.length) {
    out.push('آخر نتائج الزمالك: ' + zr.map(function (m) {
      return m.date + ' ' + (m.home || '') + ' ' + (m.score || '') + ' ' + (m.away || '');
    }).join(' | '));
  }
  const nw = all[7];
  if (nw && (nw.items || []).length) {
    out.push('آخر الأخبار (من خلاصة التطبيق، آخر ' + Math.min(8, nw.items.length) + '): ' + nw.items.slice(0, 8).map(function (i) {
      return String(i.t || '').replace(/\s*-\s*[^-]{2,40}$/, '').slice(0, 110) + ' [' + (i.d || '') + ']';
    }).join(' | '));
  }
  const allRes = ((results && results.matches) || []).slice().sort(function (a, b) {
    return String(b.date).localeCompare(String(a.date));
  }).slice(0, 8);
  if (allRes.length) {
    out.push('آخر النتايج في التطبيق: ' + allRes.map(function (m) {
      return m.date + ' ' + (m.home || '') + ' ' + (m.score || '') + ' ' + (m.away || '');
    }).join(' | '));
  }
  CTX = { at: Date.now(), text: out.join('\n') };
  return CTX.text;
}

/* ---- who is talking -------------------------------------------------------
   The page signs in with Google Identity Services and sends the ID token as a bearer.
   Nothing here trusts the client: the token's signature is checked against Google's own
   published keys, then its audience, issuer and expiry. The Groq key never leaves the Worker,
   and a signed-in user only ever gets a chat completion. */
let JWKS = { at: 0, keys: [] };

function b64urlToBytes(str) {
  const pad = str.replace(/-/g, '+').replace(/_/g, '/');
  const bin = atob(pad + '==='.slice((pad.length + 3) % 4));
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function googleKeys() {
  if (JWKS.keys.length && Date.now() - JWKS.at < 3600000) return JWKS.keys;
  const r = await fetch('https://www.googleapis.com/oauth2/v3/certs', { cf: { cacheTtl: 3600 } });
  const j = await r.json();
  JWKS = { at: Date.now(), keys: (j && j.keys) || [] };
  return JWKS.keys;
}

async function verifyIdToken(token, clientId) {
  const parts = String(token || '').split('.');
  if (parts.length !== 3) throw new Error('shape');
  const header = JSON.parse(new TextDecoder().decode(b64urlToBytes(parts[0])));
  const payload = JSON.parse(new TextDecoder().decode(b64urlToBytes(parts[1])));
  if (header.alg !== 'RS256') throw new Error('alg');
  const keys = await googleKeys();
  const jwk = keys.filter(function (k) { return k.kid === header.kid; })[0] || keys[0];
  if (!jwk) throw new Error('no key');
  const key = await crypto.subtle.importKey('jwk', jwk,
    { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
  const ok = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64urlToBytes(parts[2]),
    new TextEncoder().encode(parts[0] + '.' + parts[1]));
  if (!ok) throw new Error('sig');
  const now = Math.floor(Date.now() / 1000);
  if (!payload.exp || payload.exp < now) throw new Error('expired');
  if (payload.aud !== clientId) throw new Error('aud');
  if (payload.iss !== 'https://accounts.google.com' && payload.iss !== 'accounts.google.com') throw new Error('iss');
  return payload;
}

const ORIGINS = [
  'https://amini66744-ui.github.io',
  'null' // the app shell / a page opened from a file
];

function cors(origin) {
  const allow = ORIGINS.indexOf(origin) >= 0 ? origin : ORIGINS[0];
  return {
    'access-control-allow-origin': allow,
    'access-control-allow-methods': 'POST, OPTIONS',
    'access-control-allow-headers': 'content-type',
    'access-control-max-age': '86400',
    'vary': 'origin'
  };
}

export default {
  async fetch(req, env) {
    const origin = req.headers.get('origin') || '';
    const h = cors(origin);
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: h });
    if (req.method !== 'POST') return json({ error: 'method' }, 405, h);
    /* a look at what the assistant is given, for checking the wiring */
    if (new URL(req.url).searchParams.get('ctx')) {
      const t = await context().catch(function (e) { return 'ERR ' + e; });
      return json({ length: String(t || '').length, text: String(t || '').slice(0, 1200) }, 200, h);
    }

    /* the gate: once the client id is configured, a call without a valid Google ID token is
       refused before anything reaches the model */
    let user = null;
    if (env.GOOGLE_CLIENT_ID) {
      const tok = (req.headers.get('authorization') || '').replace(/^Bearer\s+/i, '');
      if (!tok) return json({ error: 'signin required' }, 401, h);
      try {
        user = await verifyIdToken(tok, env.GOOGLE_CLIENT_ID);
      } catch (e) {
        return json({ error: 'signin invalid' }, 401, h);
      }
    }

    let body;
    try { body = await req.json(); } catch (e) { return json({ error: 'bad json' }, 400, h); }

    const msgs = Array.isArray(body && body.messages) ? body.messages.slice(-10) : [];
    if (!msgs.length) return json({ error: 'no messages' }, 400, h);

    const clean = [];
    for (const m of msgs) {
      if (!m || (m.role !== 'user' && m.role !== 'assistant')) continue;
      const c = String(m.content || '').slice(0, 1200);
      if (c) clean.push({ role: m.role, content: c });
    }
    if (!clean.length || clean[clean.length - 1].role !== 'user') return json({ error: 'no question' }, 400, h);

    let sys = SYSTEM;
    try {
      const c = await context();
      if (c) sys = SYSTEM + '\n\nبيانات التطبيق (الأرقام الرسمية اللي تقدر تستخدمها):\n' + c;
    } catch (e) {}

    const r = await fetch('https://api.groq.com/openai/v1/chat/completions', {
      method: 'POST',
      headers: {
        'authorization': 'Bearer ' + env.GROQ_API_KEY,
        'content-type': 'application/json'
      },
      body: JSON.stringify({
        model: env.MODEL || 'openai/gpt-oss-120b',
        messages: [{ role: 'system', content: sys }].concat(clean),
        temperature: 0.6,
        max_tokens: 500
      })
    });

    const data = await r.json().catch(() => null);
    if (!r.ok) {
      const why = data && data.error && data.error.message ? data.error.message : ('groq ' + r.status);
      return json({ error: why }, 502, h);
    }
    const reply = data && data.choices && data.choices[0] && data.choices[0].message
      ? data.choices[0].message.content : '';
    if (!reply) return json({ error: 'empty reply' }, 502, h);
    return json(user ? { reply: reply, email: user.email || '' } : { reply: reply }, 200, h);
  }
};

function json(o, status, headers) {
  return new Response(JSON.stringify(o), {
    status: status || 200,
    headers: Object.assign({ 'content-type': 'application/json; charset=utf-8' }, headers || {})
  });
}
