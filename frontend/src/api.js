import axios from 'axios';

const API = 'http://localhost:8000';

// withCredentials sends the private session cookie.
const api = axios.create({ baseURL: API, withCredentials: true });
const data = (r) => r.data;

const failure = (status, body) => Object.assign(new Error('Request failed'), {
  response: { status, data: body },
});

/** Send a message and pass each event to onEvent. Resolves once the reply is saved. */
export async function streamMessage(message, chatId, onEvent) {
  const res = await fetch(`${API}/chat`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, chat_id: chatId }),
  });
  if (!res.ok) throw failure(res.status, await res.json().catch(() => ({})));

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  let finished = false;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    const lines = (buffer + value).split('\n');
    buffer = lines.pop();
    for (const line of lines) {
      const event = JSON.parse(line);
      if (event.type === 'error') throw failure(503, event);
      if (event.type === 'done') finished = true;
      onEvent(event);
    }
  }
  if (!finished) throw new Error('The reply was cut off');
}

export const signInUrl = `${API}/auth/google`;
export const getMe = () => api.get('/me').then(data);
export const signOut = () => api.post('/auth/sign-out');
export const deleteAccount = () => api.delete('/account');

export const getChats = () => api.get('/chats').then(data);
export const getChat = (id) => api.get(`/chats/${id}`).then(data);
export const deleteChat = (id) => api.delete(`/chats/${id}`);

export const getPreferences = () => api.get('/preferences').then(data);
// Without a kind, clears every saved limit.
export const clearPreferences = (kind, value) =>
  api.delete('/preferences', { params: { kind, value } }).then(data);

export const getRecipe = (id) => api.get(`/recipes/${id}`).then(data);
export const getSimilar = (id) => api.get(`/recipes/${id}/similar`).then(data);

// FastAPI sends a string `detail` for our own errors and a list for validation errors.
export const errorMessage = (err) => {
  if (!err.response) return "Sorry, I couldn't reach the server. Please try again.";
  const { detail } = err.response.data ?? {};
  if (typeof detail === 'string') return detail;
  if (err.response.status === 422) return 'Please keep your message between 1 and 1000 characters.';
  return 'Something went wrong. Please try again.';
};
