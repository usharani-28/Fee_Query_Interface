import axios from "axios";

export const TOKEN_KEY = "fqa_token";
export const USER_KEY = "fqa_user";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "",
  timeout: 120000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const hasToken = Boolean(localStorage.getItem(TOKEN_KEY));
      const url = error.config?.url || "";
      if (hasToken && !url.includes("/login") && !url.includes("/register")) {
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(USER_KEY);
        window.dispatchEvent(new Event("fqa:unauthorized"));
      }
    }
    return Promise.reject(error);
  }
);

export function unwrap(response) {
  return response?.data?.data;
}

export function errorMessage(error, fallback = "Something went wrong. Please try again.") {
  const err = error?.response?.data?.error;
  if (err?.message) return err.message;
  if (error?.code === "ECONNABORTED") return "The request timed out. The assistant may still be loading the model; please try again.";
  if (error?.message === "Network Error") return "Cannot reach the backend API. Make sure the Flask server is running on port 5000.";
  return fallback || error?.message || "Request failed.";
}

export function fieldErrors(error) {
  return error?.response?.data?.error?.details || {};
}

export async function downloadFile(url, fallbackName = "document.pdf") {
  const response = await api.get(url, { responseType: "blob" });
  const disposition = response.headers?.["content-disposition"] || "";
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  const plainMatch = /filename="?([^";]+)"?/i.exec(disposition);
  let filename = fallbackName;
  if (utf8Match) filename = decodeURIComponent(utf8Match[1]);
  else if (plainMatch) filename = plainMatch[1];
  const blobUrl = window.URL.createObjectURL(new Blob([response.data], { type: "application/pdf" }));
  const link = document.createElement("a");
  link.href = blobUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
}

export default api;
