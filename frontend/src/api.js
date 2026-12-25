// frontend/src/api.js
import axios from 'axios';

const API = 'http://localhost:8000';

export const sendMessage = (userId, message) =>
  axios.post(`${API}/chat`, { user_id: userId, message }).then(r => r.data.response);

export const getConversations = (userId) =>
  axios.get(`${API}/conversations/${userId}`).then(r => r.data);

// FastAPI sends a string `detail` for our own errors and a list for validation errors.
export const errorMessage = (err) => {
  if (!err.response) return "Sorry — couldn't reach the server.";
  const { detail } = err.response.data ?? {};
  if (typeof detail === 'string') return detail;
  if (err.response.status === 422) return 'Please keep your message between 1 and 1000 characters.';
  return 'Something went wrong. Please try again.';
};
