import axios, { type AxiosError } from "axios";
import { supabase } from "./supabase";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") || "http://localhost:8000";

export const apiClient = axios.create({
  baseURL: `${API_BASE_URL}/api/v1`,
  timeout: 65000, // Accommodates Render free-tier cold start (~12–60s)
});

apiClient.interceptors.request.use(async (config) => {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<{ error?: { message?: string; code?: string } }>) => {
    const serverMessage = error.response?.data?.error?.message;
    if (serverMessage) {
      return Promise.reject(new Error(serverMessage));
    }
    if (error.code === "ECONNABORTED") {
      return Promise.reject(new Error("Request timed out. If the backend is waking from sleep, please retry."));
    }
    return Promise.reject(error);
  }
);

export async function pingBackendHealth(): Promise<{ status: string; db_configured?: boolean }> {
  const res = await axios.get(`${API_BASE_URL}/health`, { timeout: 15000 });
  return res.data;
}
