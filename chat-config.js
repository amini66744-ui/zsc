/* Where the in-app assistant sends its questions.
   endpoint: the small proxy that holds the Groq key on the server. Leave it empty
   and the chat page says the assistant is not connected yet; set it to the
   deployed proxy URL and the page works with no other change.
   model: only a hint for the proxy (it decides), kept here so the two agree. */
window.ZSC_CHAT = {
  endpoint: 'https://zsc-chat.amini66744.workers.dev',
  /* Google OAuth client id (…apps.googleusercontent.com). Empty means the assistant is gated
     off until it is filled in and the same id is set on the Worker as GOOGLE_CLIENT_ID. */
  googleClientId: '',
  model: 'openai/gpt-oss-120b'
};
