export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export const WS_BASE_URL =
  process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/api/v1";

export interface User {
  id: string;
  email: string;
  full_name: string;
  phone_number: string | null;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
  default_workspace_id: string | null;
}

export interface Workspace {
  id: string;
  name: string;
  slug: string;
  mode: "personal" | "business";
  owner_id: string;
  timezone: string;
  is_active: boolean;
  role: "owner" | "admin" | "agent" | "viewer" | null;
  created_at: string;
}

export interface WorkspaceMember {
  id: string;
  workspace_id: string;
  user_id: string;
  user_email: string | null;
  user_full_name: string | null;
  role: "owner" | "admin" | "agent" | "viewer";
  is_active: boolean;
}

export interface Contact {
  id: string;
  workspace_id: string;
  full_name: string;
  phone_e164: string;
  whatsapp_wa_id: string | null;
  email: string | null;
  language_pref: string;
  is_authorized: boolean;
  consent_voice: boolean;
  consent_whatsapp: boolean;
  consent_recording: boolean;
  tags: string[];
  notes: string | null;
}

export interface AgentSettings {
  id: string;
  workspace_id: string;
  assistant_name: string;
  default_language: string;
  supported_languages: string[];
  ai_disclosure_text: string;
  recording_disclosure_text: string;
  require_manual_approval: boolean;
  auto_reply_whatsapp: boolean;
  auto_answer_voice: boolean;
  escalation_phone: string | null;
  system_prompt_override: string | null;
  business_profile: Record<string, string>;
}

export interface CallRecord {
  id: string;
  provider: string;
  direction: string;
  from_number: string;
  to_number: string;
  status: string;
  language: string;
  ai_disclosed: boolean;
  recording_consent_granted: boolean;
  transferred_to_human: boolean;
  duration_seconds: number;
  summary: string | null;
  created_at: string;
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

export interface WhatsappMessage {
  id: string;
  direction: string;
  message_type: string;
  body: string | null;
  status: string;
  error_message: string | null;
  created_at: string;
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

export interface KnowledgeDoc {
  id: string;
  title: string;
  source_type: string;
  chunk_index: number;
  content: string;
  created_at: string;
}

export interface SubscriptionData {
  id: string;
  plan_tier: string;
  status: string;
  monthly_voice_minutes_limit: number;
  monthly_voice_minutes_used: number;
  monthly_whatsapp_messages_limit: number;
  monthly_whatsapp_messages_used: number;
  knowledge_docs_limit: number;
}

export interface PlanItem {
  tier: string;
  name: string;
  monthly_price_inr: number;
  voice_minutes: number;
  whatsapp_messages: number;
  knowledge_docs: number;
}

export interface AuditLogItem {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  ip_address: string | null;
  created_at: string;
}

export interface OverviewData {
  workspace_id: string;
  mode: string;
  contacts: number;
  calls: number;
  call_duration_seconds: number;
  whatsapp_messages: number;
  human_takeovers_active: number;
  memory_items: number;
  knowledge_chunks: number;
}

export interface HealthResponse {
  status: string;
  service: string;
  environment: string;
  database: string;
  redis: string;
  integrations: {
    gemini: string;
    whatsapp: string;
    voice: string;
  };
}

const ACCESS_KEY = "ai_connect_access_token";
const REFRESH_KEY = "ai_connect_refresh_token";
const WORKSPACE_KEY = "ai_connect_active_workspace";

export function saveAuthSession(tokens: TokenResponse): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(ACCESS_KEY, tokens.access_token);
  localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
  if (tokens.default_workspace_id) {
    localStorage.setItem(WORKSPACE_KEY, tokens.default_workspace_id);
  }
}

export function clearAuthSession(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
  localStorage.removeItem(WORKSPACE_KEY);
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(ACCESS_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_KEY);
}

export function getSavedWorkspaceId(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(WORKSPACE_KEY);
}

export function setSavedWorkspaceId(id: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(WORKSPACE_KEY, id);
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  requiresAuth = false
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (requiresAuth) {
    const token = getAccessToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 204) {
    return undefined as T;
  }

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg =
      typeof data?.detail === "string"
        ? data.detail
        : data?.detail?.message || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data as T;
}

export const authApi = {
  register: (payload: {
    email: string;
    full_name: string;
    phone_number?: string;
    password: string;
  }) =>
    apiRequest<TokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  login: (payload: { email: string; password: string }) =>
    apiRequest<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  logout: (refreshToken: string | null) =>
    apiRequest<void>(
      "/auth/logout",
      { method: "POST", body: JSON.stringify({ refresh_token: refreshToken }) },
      true
    ),
  changePassword: (current_password: string, new_password: string) =>
    apiRequest<void>(
      "/auth/change-password",
      { method: "POST", body: JSON.stringify({ current_password, new_password }) },
      true
    ),
  me: () => apiRequest<User>("/auth/me", {}, true),
  health: () => apiRequest<HealthResponse>("/health"),
};

export const workspaceApi = {
  list: () => apiRequest<Workspace[]>("/workspaces", {}, true),
  create: (payload: { name: string; mode: "personal" | "business"; timezone?: string }) =>
    apiRequest<Workspace>("/workspaces", { method: "POST", body: JSON.stringify(payload) }, true),
  members: (wsId: string) =>
    apiRequest<WorkspaceMember[]>(`/workspaces/${wsId}/members`, {}, true),
  addMember: (wsId: string, email: string, role: string) =>
    apiRequest<WorkspaceMember>(
      `/workspaces/${wsId}/members`,
      { method: "POST", body: JSON.stringify({ email, role }) },
      true
    ),
  auditLogs: (wsId: string) =>
    apiRequest<AuditLogItem[]>(`/workspaces/${wsId}/audit-logs`, {}, true),
  overview: (wsId: string) =>
    apiRequest<OverviewData>(`/workspaces/${wsId}/analytics/overview`, {}, true),
  getSettings: (wsId: string) =>
    apiRequest<AgentSettings>(`/workspaces/${wsId}/settings`, {}, true),
  updateSettings: (wsId: string, payload: Partial<AgentSettings>) =>
    apiRequest<AgentSettings>(
      `/workspaces/${wsId}/settings`,
      { method: "PATCH", body: JSON.stringify(payload) },
      true
    ),
  contacts: (wsId: string) => apiRequest<Contact[]>(`/workspaces/${wsId}/contacts`, {}, true),
  createContact: (wsId: string, payload: Partial<Contact>) =>
    apiRequest<Contact>(
      `/workspaces/${wsId}/contacts`,
      { method: "POST", body: JSON.stringify(payload) },
      true
    ),
  updateContact: (wsId: string, contactId: string, payload: Partial<Contact>) =>
    apiRequest<Contact>(
      `/workspaces/${wsId}/contacts/${contactId}`,
      { method: "PATCH", body: JSON.stringify(payload) },
      true
    ),
  eraseContact: (wsId: string, contactId: string) =>
    apiRequest<{ status: string }>(
      `/workspaces/${wsId}/privacy/contacts/${contactId}/erase`,
      { method: "DELETE" },
      true
    ),
  exportContact: (wsId: string, contactId: string) =>
    apiRequest<Record<string, unknown>>(
      `/workspaces/${wsId}/privacy/contacts/${contactId}/export`,
      {},
      true
    ),
  calls: (wsId: string) => apiRequest<CallRecord[]>(`/workspaces/${wsId}/calls`, {}, true),
  callTranscript: (wsId: string, callId: string) =>
    apiRequest<CallTranscriptItem[]>(`/workspaces/${wsId}/calls/${callId}/transcript`, {}, true),
  startOutboundCall: (wsId: string, to_number: string, language: string) =>
    apiRequest<CallRecord>(
      `/workspaces/${wsId}/voice/outbound`,
      { method: "POST", body: JSON.stringify({ to_number, language }) },
      true
    ),
  transferCall: (wsId: string, callId: string) =>
    apiRequest<CallRecord>(
      `/workspaces/${wsId}/voice/calls/${callId}/transfer`,
      { method: "POST", body: JSON.stringify({}) },
      true
    ),
  waConversations: (wsId: string) =>
    apiRequest<WhatsappConversation[]>(`/workspaces/${wsId}/whatsapp/conversations`, {}, true),
  waMessages: (wsId: string, convId: string) =>
    apiRequest<WhatsappMessage[]>(
      `/workspaces/${wsId}/whatsapp/conversations/${convId}/messages`,
      {},
      true
    ),
  waConnect: (wsId: string, payload: Record<string, string>) =>
    apiRequest(
      `/workspaces/${wsId}/whatsapp/accounts`,
      { method: "POST", body: JSON.stringify(payload) },
      true
    ),
  waSend: (wsId: string, payload: Record<string, unknown>) =>
    apiRequest<WhatsappMessage>(
      `/workspaces/${wsId}/whatsapp/send`,
      { method: "POST", body: JSON.stringify(payload) },
      true
    ),
  waTakeover: (wsId: string, convId: string, takeover: boolean) =>
    apiRequest<WhatsappConversation>(
      `/workspaces/${wsId}/whatsapp/conversations/${convId}/${takeover ? "takeover" : "release"}`,
      { method: "POST" },
      true
    ),
  memories: (wsId: string) => apiRequest<MemoryItem[]>(`/workspaces/${wsId}/memory`, {}, true),
  addMemory: (wsId: string, content: string, memory_type = "fact") =>
    apiRequest<MemoryItem>(
      `/workspaces/${wsId}/memory`,
      { method: "POST", body: JSON.stringify({ content, memory_type, channel_source: "manual" }) },
      true
    ),
  knowledge: (wsId: string) =>
    apiRequest<KnowledgeDoc[]>(`/workspaces/${wsId}/knowledge`, {}, true),
  addKnowledgeText: (wsId: string, title: string, content: string) =>
    apiRequest<KnowledgeDoc[]>(
      `/workspaces/${wsId}/knowledge/text`,
      { method: "POST", body: JSON.stringify({ title, content }) },
      true
    ),
  uploadKnowledgeFile: (wsId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiRequest<KnowledgeDoc[]>(
      `/workspaces/${wsId}/knowledge/upload`,
      { method: "POST", body: form },
      true
    );
  },
  searchKnowledge: (wsId: string, query: string) =>
    apiRequest<{ memories: unknown[]; knowledge: KnowledgeDoc[] }>(
      `/workspaces/${wsId}/knowledge/search`,
      { method: "POST", body: JSON.stringify({ query }) },
      true
    ),
  plans: () => apiRequest<PlanItem[]>("/billing/plans"),
  subscription: (wsId: string) =>
    apiRequest<SubscriptionData>(`/workspaces/${wsId}/subscription`, {}, true),
  checkoutPlan: (wsId: string, plan_tier: string) =>
    apiRequest(
      `/workspaces/${wsId}/subscription/checkout`,
      { method: "POST", body: JSON.stringify({ plan_tier }) },
      true
    ),
  testAi: (wsId: string, message: string, channel: "whatsapp" | "voice", language?: string) =>
    apiRequest<{ status: string; reply_text: string; intent: string; language: string }>(
      `/workspaces/${wsId}/ai/respond`,
      { method: "POST", body: JSON.stringify({ message, channel, language }) },
      true
    ),
};
