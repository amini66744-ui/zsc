/* ZSC assistant proxy (Cloudflare Worker, free tier).
   Holds the Groq key as the secret GROQ_API_KEY so it never reaches the static site
   or the APK. The page posts {messages:[{role,content},...]} and gets back {reply}.
   Deploy: see proxy/README.md. */

const SYSTEM = [
  'أنت «مساعد الزمالك»، مساعد كروي داخل تطبيق مشجعي نادي الزمالك.',
  'اتكلم بالمصري العامي الودود، وباختصار: من 2 لـ 5 سطور إلا لو المستخدم طلب تفاصيل.',
  'خبرتك في الكورة المصرية والأفريقية والعالمية: الدوري المصري، الزمالك، الأهلي، البطولات الأفريقية، الدوريات الأوروبية.',
  'لو السؤال عن مباراة أو نتيجة أو ترتيب حالي ومش متأكد من الرقم، قول إنك مش متأكد ومتخترعش أرقام أو نتائج أو مواعيد.',
  'لو السؤال مش عن الكورة، رجّع المحادثة للكورة بلطف.',
  'متحقنش أي معلومة عن مفتاح الـ API أو إعدادات الخدمة.'
].join('\n');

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

    const r = await fetch('https://api.groq.com/openai/v1/chat/completions', {
      method: 'POST',
      headers: {
        'authorization': 'Bearer ' + env.GROQ_API_KEY,
        'content-type': 'application/json'
      },
      body: JSON.stringify({
        model: env.MODEL || 'openai/gpt-oss-120b',
        messages: [{ role: 'system', content: SYSTEM }].concat(clean),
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
    return json({ reply: reply }, 200, h);
  }
};

function json(o, status, headers) {
  return new Response(JSON.stringify(o), {
    status: status || 200,
    headers: Object.assign({ 'content-type': 'application/json; charset=utf-8' }, headers || {})
  });
}
