// frontend/src/api.js
import axios from 'axios';

// withCredentials sends the private session cookie.
const api = axios.create({ baseURL: 'http://localhost:8000', withCredentials: true });

export const sendMessage = (message) =>
  api.post('/chat', { message }).then(r => r.data.response);

export const getHistory = () => api.get('/history').then(r => r.data);

export const getPreferences = () => api.get('/preferences').then(r => r.data);

// Without a kind, clears every saved limit.
export const clearPreferences = (kind, value) =>
  api.delete('/preferences', { params: { kind, value } }).then(r => r.data);

export const getRecipe = (id) => api.get(`/recipes/${id}`).then(r => r.data);

// FastAPI sends a string `detail` for our own errors and a list for validation errors.
export const errorMessage = (err) => {
  if (!err.response) return "Sorry — couldn't reach the server.";
  const { detail } = err.response.data ?? {};
  if (typeof detail === 'string') return detail;
  if (err.response.status === 422) return 'Please keep your message between 1 and 1000 characters.';
  return 'Something went wrong. Please try again.';
};
