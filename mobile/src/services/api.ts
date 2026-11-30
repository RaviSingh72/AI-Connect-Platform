import * as SecureStore from "expo-secure-store";

export const API_URL = process.env.EXPO_PUBLIC_API_URL || "http://10.0.2.2:8000/api/v1";

const ACCESS_TOKEN_KEY = "ai_connect_access_token";

export interface Workspace {
  id: string;
  name: string;
  mode: "personal" | "business";
  role: string | null;
}

export interface CallItem {
  id: string;
  direction: string;
  from_number: string;
  to_number: string;
  status: string;
  language: string;
  summary: string | null;
  transferred_to_human: boolean;
}

export interface WhatsappConversation {
  id: string;
  status: string;
  language: string;
  summary: string | null;
  last_message_at: string;
}

export interface ContactItem {
  id: string;
  full_name: string;
  phone_e164: string;
  language_pref: string;
  is_authorized: boolean;
  consent_voice: boolean;
  consent_whatsapp: boolean;
}

export async function getToken(): Promise<string | null> {
  return SecureStore.getItemAsync(ACCESS_TOKEN_KEY);
}

export async function setToken(token: string): Promise<void> {
  await SecureStore.setItemAsync(ACCESS_TOKEN_KEY, token);
}

export async function clearToken(): Promise<void> {
  await SecureStore.deleteItemAsync(ACCESS_TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}, auth = false): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (auth) {
    const token = await getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data?.detail?.message || data?.detail || `HTTP ${res.status}`);
  }
  return data as T;
}

export const mobileApi = {
  login: (email: string, password: string) =>
    request<{ access_token: string; default_workspace_id: string | null }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (full_name: string, email: string, password: string) =>
    request<{ access_token: string; default_workspace_id: string | null }>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ full_name, email, password }),
    }),
  registerDeviceToken: (token: string) =>
    request<void>(
      "/auth/device-token",
      { method: "POST", body: JSON.stringify({ token, platform: "android" }) },
      true
    ),
  workspaces: () => request<Workspace[]>("/workspaces", {}, true),
  overview: (wsId: string) =>
    request<Record<string, number | string>>(`/workspaces/${wsId}/analytics/overview`, {}, true),
  calls: (wsId: string) => request<CallItem[]>(`/workspaces/${wsId}/calls`, {}, true),
  transferCall: (wsId: string, callId: string) =>
    request<CallItem>(
      `/workspaces/${wsId}/voice/calls/${callId}/transfer`,
      { method: "POST", body: JSON.stringify({}) },
      true
    ),
  conversations: (wsId: string) =>
    request<WhatsappConversation[]>(`/workspaces/${wsId}/whatsapp/conversations`, {}, true),
  toggleTakeover: (wsId: string, convId: string, takeover: boolean) =>
    request<WhatsappConversation>(
      `/workspaces/${wsId}/whatsapp/conversations/${convId}/${takeover ? "takeover" : "release"}`,
      { method: "POST" },
      true
    ),
  contacts: (wsId: string) => request<ContactItem[]>(`/workspaces/${wsId}/contacts`, {}, true),
};
