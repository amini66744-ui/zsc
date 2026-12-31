/* Same proxy as proxy/worker.js, as a Vercel Node function (Hobby plan, free).
   Env var: GROQ_API_KEY (set in the Vercel dashboard, never in the repo). */
const SYSTEM = [
  'أنت «مساعد الزمالك»، مساعد كروي داخل تطبيق مشجعي نادي الزمالك.',
  'اتكلم بالمصري العامي الودود، وباختصار: من 2 لـ 5 سطور إلا لو المستخدم طلب تفاصيل.',
  'خبرتك في الكورة المصرية والأفريقية والعالمية: الدوري المصري، الزمالك، الأهلي، البطولات الأفريقية، الدوريات الأوروبية.',
  'لو السؤال عن مباراة أو نتيجة أو ترتيب حالي ومش متأكد من الرقم، قول إنك مش متأكد ومتخترعش أرقام أو نتائج أو مواعيد.',
  'لو السؤال مش عن الكورة، رجّع المحادثة للكورة بلطف.',
  'متحقنش أي معلومة عن مفتاح الـ API أو إعدادات الخدمة.'
].join('\n');

module.exports = async function (req, res) {
  res.setHeader('access-control-allow-origin', 'https://amini66744-ui.github.io');
  res.setHeader('access-control-allow-methods', 'POST, OPTIONS');
  res.setHeader('access-control-allow-headers', 'content-type');
  if (req.method === 'OPTIONS') return res.status(204).end();
  if (req.method !== 'POST') return res.status(405).json({ error: 'method' });

  const body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {});
  const msgs = Array.isArray(body.messages) ? body.messages.slice(-10) : [];
  const clean = [];
  for (const m of msgs) {
    if (!m || (m.role !== 'user' && m.role !== 'assistant')) continue;
    const c = String(m.content || '').slice(0, 1200);
    if (c) clean.push({ role: m.role, content: c });
  }
  if (!clean.length || clean[clean.length - 1].role !== 'user') return res.status(400).json({ error: 'no question' });

  const r = await fetch('https://api.groq.com/openai/v1/chat/completions', {
    method: 'POST',
    headers: { authorization: 'Bearer ' + process.env.GROQ_API_KEY, 'content-type': 'application/json' },
    body: JSON.stringify({
      model: process.env.MODEL || 'openai/gpt-oss-120b',
      messages: [{ role: 'system', content: SYSTEM }].concat(clean),
      temperature: 0.6,
      max_tokens: 500
    })
  });
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    const why = data && data.error && data.error.message ? data.error.message : ('groq ' + r.status);
    return res.status(502).json({ error: why });
  }
  const reply = data && data.choices && data.choices[0] && data.choices[0].message ? data.choices[0].message.content : '';
  if (!reply) return res.status(502).json({ error: 'empty reply' });
  return res.status(200).json({ reply });
};
