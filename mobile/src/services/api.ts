import * as SecureStore from "expo-secure-store";

const RAW_API_URL =
  process.env.EXPO_PUBLIC_API_URL?.trim() || "http://10.0.2.2:8000/api/v1";

export const API_URL = RAW_API_URL.replace(/\/+$/, "");

export const WS_URL = (
  process.env.EXPO_PUBLIC_WS_URL?.trim() ||
  API_URL.replace(/^https:\/\//i, "wss://").replace(/^http:\/\//i, "ws://")
).replace(/\/+$/, "");

export function isProductionBackendConfigured(): boolean {
  return (
    API_URL.startsWith("https://") &&
    !API_URL.includes("your-railway-app") &&
    !API_URL.includes("example.com")
  );
}

const ACCESS_TOKEN_KEY = "ai_connect_access_token";
const REFRESH_TOKEN_KEY = "ai_connect_refresh_token";
const WORKSPACE_ID_KEY = "ai_connect_active_workspace_id";

export interface AuthTokensResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  default_workspace_id: string | null;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  phone_number: string | null;
}

export interface Workspace {
  id: string;
  name: string;
  mode: "personal" | "business";
  role: string | null;
  timezone: string;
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
  recording_consent_granted: boolean;
}

export interface CallTranscriptItem {
  id: string;
  speaker: string;
  text: string;
  language: string;
  sequence_index: number;
}

export interface WhatsappConversation {
  id: string;
  status: "active" | "human_takeover" | "closed";
  language: string;
  summary: string | null;
  last_message_at: string;
}

export interface WhatsappMessageItem {
  id: string;
  direction: string;
  message_type: string;
  body: string | null;
  status: string;
  created_at: string;
}

export interface ContactItem {
  id: string;
  full_name: string;
  phone_e164: string;
  language_pref: string;
  is_authorized: boolean;
  consent_voice: boolean;
  consent_whatsapp: boolean;
  consent_recording: boolean;
}

export interface MemoryItem {
  id: string;
  contact_id: string | null;
  channel_source: string;
  memory_type: string;
  content: string;
  importance: number;
  created_at: string;
}

export async function getToken(): Promise<string | null> {
  return SecureStore.getItemAsync(ACCESS_TOKEN_KEY);
}

export async function getRefreshToken(): Promise<string | null> {
  return SecureStore.getItemAsync(REFRESH_TOKEN_KEY);
}

export async function getSavedWorkspaceId(): Promise<string | null> {
  return SecureStore.getItemAsync(WORKSPACE_ID_KEY);
}

export async function setSavedWorkspaceId(workspaceId: string): Promise<void> {
  await SecureStore.setItemAsync(WORKSPACE_ID_KEY, workspaceId);
}

export async function saveAuthSession(tokens: AuthTokensResponse): Promise<void> {
  await SecureStore.setItemAsync(ACCESS_TOKEN_KEY, tokens.access_token);
  await SecureStore.setItemAsync(REFRESH_TOKEN_KEY, tokens.refresh_token);
  if (tokens.default_workspace_id) {
    await SecureStore.setItemAsync(WORKSPACE_ID_KEY, tokens.default_workspace_id);
  }
}

export async function clearAuthSession(): Promise<void> {
  await SecureStore.deleteItemAsync(ACCESS_TOKEN_KEY);
  await SecureStore.deleteItemAsync(REFRESH_TOKEN_KEY);
  await SecureStore.deleteItemAsync(WORKSPACE_ID_KEY);
}

export function getWorkspaceEventsWsUrl(workspaceId: string, accessToken: string): string {
  return `${WS_URL}/ws/workspaces/${workspaceId}/events?token=${encodeURIComponent(accessToken)}`;
}

export function getVoiceStreamWsUrl(callId: string): string {
  return `${WS_URL}/voice/stream/${callId}`;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

let refreshPromise: Promise<boolean> | null = null;

async function tryRefreshSession(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const refreshToken = await getRefreshToken();
      if (!refreshToken) return false;
      const res = await fetch(`${API_URL}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!res.ok) return false;
      const data = (await res.json()) as AuthTokensResponse;
      await saveAuthSession(data);
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  auth = false,
  allowRetry = true
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (auth) {
    const token = await getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (res.status === 401 && auth && allowRetry) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return request<T>(path, options, auth, false);
    }
    await clearAuthSession();
  }

  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : data?.detail?.message || `HTTP ${res.status}`;
    throw new ApiError(detail, res.status);
  }
  return data as T;
}

export const mobileApi = {
  health: () =>
    request<{
      status: string;
      integrations: { gemini: string; whatsapp: string; voice: string };
    }>("/health"),
  login: (email: string, password: string) =>
    request<AuthTokensResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (full_name: string, email: string, password: string) =>
    request<AuthTokensResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ full_name, email, password }),
    }),
  logout: async () => {
    const refreshToken = await getRefreshToken();
    try {
      await request<void>(
        "/auth/logout",
        { method: "POST", body: JSON.stringify({ refresh_token: refreshToken }) },
        true,
        false
      );
    } finally {
      await clearAuthSession();
    }
  },
  me: () => request<UserProfile>("/auth/me", {}, true),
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
  callTranscript: (wsId: string, callId: string) =>
    request<CallTranscriptItem[]>(`/workspaces/${wsId}/calls/${callId}/transcript`, {}, true),
  startOutboundCall: (wsId: string, to_number: string, language = "hinglish") =>
    request<CallItem>(
      `/workspaces/${wsId}/voice/outbound`,
      { method: "POST", body: JSON.stringify({ to_number, language }) },
      true
    ),
  transferCall: (wsId: string, callId: string) =>
    request<CallItem>(
      `/workspaces/${wsId}/voice/calls/${callId}/transfer`,
      { method: "POST", body: JSON.stringify({}) },
      true
    ),
  conversations: (wsId: string) =>
    request<WhatsappConversation[]>(`/workspaces/${wsId}/whatsapp/conversations`, {}, true),
  conversationMessages: (wsId: string, convId: string) =>
    request<WhatsappMessageItem[]>(
      `/workspaces/${wsId}/whatsapp/conversations/${convId}/messages`,
      {},
      true
    ),
  sendWhatsappText: (wsId: string, to_phone_e164: string, text: string, conversation_id?: string) =>
    request<WhatsappMessageItem>(
      `/workspaces/${wsId}/whatsapp/send`,
      {
        method: "POST",
        body: JSON.stringify({
          to_phone_e164,
          message_type: "text",
          text,
          conversation_id: conversation_id || null,
        }),
      },
      true
    ),
  toggleTakeover: (wsId: string, convId: string, takeover: boolean) =>
    request<WhatsappConversation>(
      `/workspaces/${wsId}/whatsapp/conversations/${convId}/${takeover ? "takeover" : "release"}`,
      { method: "POST" },
      true
    ),
  contacts: (wsId: string) => request<ContactItem[]>(`/workspaces/${wsId}/contacts`, {}, true),
  createContact: (wsId: string, full_name: string, phone_e164: string, language_pref = "hinglish") =>
    request<ContactItem>(
      `/workspaces/${wsId}/contacts`,
      { method: "POST", body: JSON.stringify({ full_name, phone_e164, language_pref }) },
      true
    ),
  updateContactConsent: (wsId: string, contactId: string, payload: Partial<ContactItem>) =>
    request<ContactItem>(
      `/workspaces/${wsId}/contacts/${contactId}`,
      { method: "PATCH", body: JSON.stringify(payload) },
      true
    ),
  memories: (wsId: string) => request<MemoryItem[]>(`/workspaces/${wsId}/memory`, {}, true),
  addMemory: (wsId: string, content: string, memory_type = "fact") =>
    request<MemoryItem>(
      `/workspaces/${wsId}/memory`,
      {
        method: "POST",
        body: JSON.stringify({ content, memory_type, channel_source: "manual" }),
      },
      true
    ),
};
