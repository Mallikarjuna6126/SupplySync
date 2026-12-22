import axios from 'axios';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

const apiClient = axios.create({
  baseURL: API_BASE_URL || '',
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

export function extractErrorMessage(err) {
  if (err?.response?.data?.detail) {
    return typeof err.response.data.detail === 'string'
      ? err.response.data.detail
      : JSON.stringify(err.response.data.detail);
  }
  if (err?.message) {
    return err.message;
  }
  return 'Unexpected network error while communicating with the backend.';
}

export const supplySyncApi = {
  health: () => apiClient.get('/api/health').then((r) => r.data),
  getScenarios: () => apiClient.get('/api/scenarios').then((r) => r.data),
  listSimulations: () => apiClient.get('/api/simulations').then((r) => r.data),
  createSimulation: (payload) =>
    apiClient.post('/api/simulations', payload).then((r) => r.data),
  startSimulation: (id) =>
    apiClient.post(`/api/simulations/${id}/start`).then((r) => r.data),
  getState: (id) =>
    apiClient.get(`/api/simulations/${id}/state`).then((r) => r.data),
  getHistory: (id) =>
    apiClient.get(`/api/simulations/${id}/history`).then((r) => r.data),
  applyShock: (id, payload) =>
    apiClient.post(`/api/simulations/${id}/shock`, payload).then((r) => r.data),
  replan: (id) =>
    apiClient.post(`/api/simulations/${id}/replan`).then((r) => r.data),
  getMetrics: (id) =>
    apiClient.get(`/api/simulations/${id}/metrics`).then((r) => r.data),
  getComparison: (id) =>
    apiClient.get(`/api/simulations/${id}/compare`).then((r) => r.data),
  resetSimulation: (id) =>
    apiClient.post(`/api/simulations/${id}/reset`).then((r) => r.data),
};
