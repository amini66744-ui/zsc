# ZSC assistant proxy

The app is a static site on GitHub Pages (plus the APK shell), so it cannot hold an
API key. This folder is the small server in front of Groq that holds the key.

- `worker.js` + `wrangler.toml` — Cloudflare Worker (the route we picked).
- `vercel/api/chat.js` — same logic as a Vercel function, if a Vercel account is easier.

The page calls it: `POST {messages:[{role,content}...]}` → `{reply:"..."}`.

Before answering, the Worker reads the app's own data files (top scorers, tables, Zamalek's
fixtures and results) and hands them to the model as the only source of numbers, so the chat
cannot invent a scorer or a score. `POST ?ctx=1` prints that block, for checking the wiring.

Deployed at https://zsc-chat.amini66744.workers.dev (Worker `zsc-chat`, account
905b0fa879f2bd270c9ab7c682a208be), with `GROQ_API_KEY` stored as a Worker secret.

## Deploy (Cloudflare, free plan, no card)

```bash
cd proxy
npx wrangler deploy                 # needs a Cloudflare login once
npx wrangler secret put GROQ_API_KEY   # paste the key from the vault, not from chat
```

Then put the printed `https://zsc-chat.<account>.workers.dev` URL into
`chat-config.js` as `endpoint` and push.

## What it costs

- Cloudflare Workers free plan: 100,000 requests/day, no charge, no card.
- Groq: free tier on the account's key; paid tokens only if the account is upgraded.
