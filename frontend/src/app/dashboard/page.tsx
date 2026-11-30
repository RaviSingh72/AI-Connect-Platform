"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  BookOpen,
  Bot,
  Brain,
  Briefcase,
  CreditCard,
  History,
  LayoutDashboard,
  Lock,
  LogOut,
  MessageSquare,
  PhoneCall,
  Plus,
  Radio,
  User as UserIcon,
  Users,
} from "lucide-react";
import {
  AgentSettings,
  AuditLogItem,
  authApi,
  CallRecord,
  CallTranscriptItem,
  clearAuthSession,
  Contact,
  getAccessToken,
  getRefreshToken,
  getSavedWorkspaceId,
  HealthResponse,
  KnowledgeDoc,
  MemoryItem,
  OverviewData,
  PlanItem,
  setSavedWorkspaceId,
  SubscriptionData,
  User,
  WhatsappConversation,
  WhatsappMessage,
  Workspace,
  workspaceApi,
  WorkspaceMember,
  WS_BASE_URL,
} from "@/lib/api";

type Section =
  | "overview"
  | "personal"
  | "business"
  | "calling"
  | "whatsapp"
  | "contacts"
  | "ai_settings"
  | "memory"
  | "knowledge"
  | "call_history"
  | "analytics"
  | "subscription"
  | "security";

const NAV_ITEMS: { id: Section; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "personal", label: "Personal Mode", icon: UserIcon },
  { id: "business", label: "Business Mode", icon: Briefcase },
  { id: "calling", label: "Calling", icon: PhoneCall },
  { id: "whatsapp", label: "WhatsApp Chats", icon: MessageSquare },
  { id: "contacts", label: "Contacts", icon: Users },
  { id: "ai_settings", label: "AI Settings", icon: Bot },
  { id: "memory", label: "Memory", icon: Brain },
  { id: "knowledge", label: "Knowledge Base", icon: BookOpen },
  { id: "call_history", label: "Call History", icon: History },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
  { id: "subscription", label: "Subscription", icon: CreditCard },
  { id: "security", label: "Security Settings", icon: Lock },
];

export default function DashboardPage() {
  const router = useRouter();
  const [section, setSection] = useState<Section>("overview");
  const [user, setUser] = useState<User | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [settings, setSettings] = useState<AgentSettings | null>(null);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [calls, setCalls] = useState<CallRecord[]>([]);
  const [selectedTranscript, setSelectedTranscript] = useState<CallTranscriptItem[]>([]);
  const [conversations, setConversations] = useState<WhatsappConversation[]>([]);
  const [selectedConvId, setSelectedConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<WhatsappMessage[]>([]);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [knowledge, setKnowledge] = useState<KnowledgeDoc[]>([]);
  const [subscription, setSubscription] = useState<SubscriptionData | null>(null);
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [wsConnected, setWsConnected] = useState(false);
  const [liveEvents, setLiveEvents] = useState<string[]>([]);
  const [banner, setBanner] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // Form states
  const [bizName, setBizName] = useState("");
  const [memberEmail, setMemberEmail] = useState("");
  const [newContactName, setNewContactName] = useState("");
  const [newContactPhone, setNewContactPhone] = useState("");
  const [newContactLang, setNewContactLang] = useState("hinglish");
  const [callPhone, setCallPhone] = useState("");
  const [callLang, setCallLang] = useState("hinglish");
  const [waToPhone, setWaToPhone] = useState("");
  const [waText, setWaText] = useState("");
  const [waPhoneId, setWaPhoneId] = useState("");
  const [waWabaId, setWaWabaId] = useState("");
  const [waDisplayPhone, setWaDisplayPhone] = useState("");
  const [waVerifyToken, setWaVerifyToken] = useState("");
  const [waAccessToken, setWaAccessToken] = useState("");
  const [memoryInput, setMemoryInput] = useState("");
  const [kbTitle, setKbTitle] = useState("");
  const [kbContent, setKbContent] = useState("");
  const [kbSearchQuery, setKbSearchQuery] = useState("");
  const [kbSearchResults, setKbSearchResults] = useState<KnowledgeDoc[]>([]);
  const [aiTestMsg, setAiTestMsg] = useState("");
  const [aiTestReply, setAiTestReply] = useState<string | null>(null);
  const [currPw, setCurrPw] = useState("");
  const [newPw, setNewPw] = useState("");

  const loadWorkspaceData = useCallback(async (wsId: string) => {
    const [ov, cfg, ct, memList, callList, convList, memItems, kbList, subData, mList] =
      await Promise.all([
        workspaceApi.overview(wsId),
        workspaceApi.getSettings(wsId),
        workspaceApi.contacts(wsId),
        workspaceApi.members(wsId),
        workspaceApi.calls(wsId),
        workspaceApi.waConversations(wsId),
        workspaceApi.memories(wsId),
        workspaceApi.knowledge(wsId),
        workspaceApi.subscription(wsId),
        workspaceApi.plans(),
      ]);
    setOverview(ov);
    setSettings(cfg);
    setContacts(ct);
    setMembers(memList);
    setCalls(callList);
    setConversations(convList);
    setMemories(memItems);
    setKnowledge(kbList);
    setSubscription(subData);
    setPlans(mList);
    try {
      const logs = await workspaceApi.auditLogs(wsId);
      setAuditLogs(logs);
    } catch {
      setAuditLogs([]);
    }
  }, []);

  useEffect(() => {
    async function init() {
      if (!getAccessToken()) {
        router.replace("/login");
        return;
      }
      try {
        const [me, wsList, healthData] = await Promise.all([
          authApi.me(),
          workspaceApi.list(),
          authApi.health(),
        ]);
        setUser(me);
        setWorkspaces(wsList);
        setHealth(healthData);
        const saved = getSavedWorkspaceId();
        const match = wsList.find((w) => w.id === saved) || wsList[0] || null;
        if (match) {
          setActiveId(match.id);
          setSavedWorkspaceId(match.id);
          await loadWorkspaceData(match.id);
        }
      } catch {
        clearAuthSession();
        router.replace("/login");
      } finally {
        setLoading(false);
      }
    }
    init();
  }, [router, loadWorkspaceData]);

  useEffect(() => {
    if (!activeId) return;
    const token = getAccessToken();
    if (!token) return;
    const ws = new WebSocket(`${WS_BASE_URL}/ws/workspaces/${activeId}/events?token=${token}`);
    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = (evt) => {
      try {
        const parsed = JSON.parse(evt.data);
        setLiveEvents((prev) => [`${parsed.type}`, ...prev.slice(0, 9)]);
      } catch {
        // ignore non-json frames
      }
    };
    return () => ws.close();
  }, [activeId]);

  async function selectWorkspace(wsId: string) {
    setActiveId(wsId);
    setSavedWorkspaceId(wsId);
    setBanner(null);
    await loadWorkspaceData(wsId);
  }

  async function handleCreateBusiness(e: FormEvent) {
    e.preventDefault();
    setBanner(null);
    try {
      const created = await workspaceApi.create({ name: bizName, mode: "business" });
      setWorkspaces((prev) => [...prev, created]);
      setBizName("");
      await selectWorkspace(created.id);
      setBanner(`Business workspace "${created.name}" created.`);
    } catch (err) {
      setBanner(err instanceof Error ? err.message : "Failed to create workspace.");
    }
  }

  async function handleLogout() {
    try {
      await authApi.logout(getRefreshToken());
    } catch {
      // ignore
    }
    clearAuthSession();
    router.push("/login");
  }

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-950 text-slate-300">
        Loading AI Connect Dashboard...
      </main>
    );
  }

  const activeWorkspace = workspaces.find((w) => w.id === activeId) || null;

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      {/* Sidebar */}
      <aside className="hidden w-64 flex-col border-r border-slate-800 bg-slate-900/70 p-4 lg:flex">
        <div className="flex items-center gap-2.5 px-2 py-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-sm font-bold">
            AC
          </div>
          <div>
            <p className="text-sm font-bold text-white">AI Connect</p>
            <p className="text-[11px] text-slate-400">{user?.email}</p>
          </div>
        </div>

        <div className="mt-4">
          <label className="px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Active Workspace
          </label>
          <select
            value={activeId || ""}
            onChange={(e) => selectWorkspace(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white"
          >
            {workspaces.map((ws) => (
              <option key={ws.id} value={ws.id}>
                {ws.name} ({ws.mode})
              </option>
            ))}
          </select>
        </div>

        <nav className="mt-5 flex-1 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setSection(id)}
              className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs font-medium transition ${
                section === id
                  ? "bg-indigo-600 text-white"
                  : "text-slate-300 hover:bg-slate-800/80"
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <button
          onClick={handleLogout}
          className="mt-4 flex items-center justify-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </aside>

      {/* Main Content */}
      <div className="flex-1 overflow-y-auto">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/40 px-6 py-4">
          <div>
            <h1 className="text-lg font-bold text-white">
              {NAV_ITEMS.find((n) => n.id === section)?.label}
            </h1>
            <p className="text-xs text-slate-400">
              {activeWorkspace?.name} • Mode:{" "}
              <span className="capitalize text-indigo-300">{activeWorkspace?.mode}</span> • Role:{" "}
              <span className="capitalize">{activeWorkspace?.role}</span>
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs ${
                wsConnected
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-slate-700 bg-slate-900 text-slate-400"
              }`}
            >
              <Radio className="h-3 w-3" />
              {wsConnected ? "Live WS Connected" : "WS Disconnected"}
            </span>
            <select
              value={section}
              onChange={(e) => setSection(e.target.value as Section)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs lg:hidden"
            >
              {NAV_ITEMS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>
        </header>

        <div className="mx-auto max-w-6xl space-y-6 p-6">
          {banner && (
            <div className="rounded-xl border border-indigo-500/40 bg-indigo-500/10 px-4 py-3 text-sm text-indigo-200">
              {banner}
            </div>
          )}

          {/* OVERVIEW */}
          {section === "overview" && (
            <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {[
                  ["Total Calls", overview?.calls ?? 0],
                  ["WhatsApp Messages", overview?.whatsapp_messages ?? 0],
                  ["Authorized Contacts", overview?.contacts ?? 0],
                  ["Active Human Takeovers", overview?.human_takeovers_active ?? 0],
                ].map(([label, val]) => (
                  <div
                    key={String(label)}
                    className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
                  >
                    <p className="text-xs text-slate-400">{label}</p>
                    <p className="mt-2 text-3xl font-bold text-white">{val}</p>
                  </div>
                ))}
              </div>

              <div className="grid gap-6 lg:grid-cols-2">
                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                  <h2 className="text-sm font-semibold text-slate-200">
                    External Integration Readiness
                  </h2>
                  <div className="mt-4 grid gap-3 sm:grid-cols-3">
                    {health &&
                      Object.entries(health.integrations).map(([k, v]) => (
                        <div
                          key={k}
                          className="rounded-xl border border-slate-800 bg-slate-950 p-3.5"
                        >
                          <p className="text-[11px] uppercase text-slate-400">{k}</p>
                          <p
                            className={`mt-1 text-xs font-semibold ${
                              v === "configured" ? "text-emerald-400" : "text-amber-300"
                            }`}
                          >
                            {v.replace("_", " ")}
                          </p>
                        </div>
                      ))}
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                  <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
                    <Activity className="h-4 w-4 text-indigo-400" />
                    Real-Time Event Stream
                  </h2>
                  <div className="mt-3 space-y-1.5 text-xs text-slate-400">
                    {liveEvents.length === 0
                      ? "Listening for live call & WhatsApp events..."
                      : liveEvents.map((ev, i) => (
                          <div key={i} className="rounded bg-slate-950 px-3 py-1.5 text-slate-300">
                            {ev}
                          </div>
                        ))}
                  </div>
                </div>
              </div>
            </>
          )}

          {/* PERSONAL MODE */}
          {section === "personal" && settings && activeId && (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
              <h2 className="text-base font-semibold text-white">
                Personal AI Assistant Controls
              </h2>
              <p className="text-sm text-slate-400">
                Personal Mode restricts automation to authorized contacts and official APIs only (no
                unauthorized personal SIM or unofficial WhatsApp Web scraping).
              </p>
              <div className="flex flex-wrap gap-4 pt-2">
                <button
                  onClick={async () => {
                    const updated = await workspaceApi.updateSettings(activeId, {
                      require_manual_approval: !settings.require_manual_approval,
                    });
                    setSettings(updated);
                    setBanner("Updated Personal Mode manual approval policy.");
                  }}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-4 py-2 text-xs font-semibold text-white hover:border-indigo-500"
                >
                  Manual Approval: {settings.require_manual_approval ? "REQUIRED" : "AUTO"}
                </button>
                <button
                  onClick={async () => {
                    const updated = await workspaceApi.updateSettings(activeId, {
                      auto_reply_whatsapp: !settings.auto_reply_whatsapp,
                    });
                    setSettings(updated);
                  }}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-4 py-2 text-xs font-semibold text-white"
                >
                  WhatsApp Auto-Reply: {settings.auto_reply_whatsapp ? "ON" : "OFF"}
                </button>
              </div>
            </div>
          )}

          {/* BUSINESS MODE */}
          {section === "business" && activeId && (
            <div className="grid gap-6 lg:grid-cols-2">
              <form
                onSubmit={handleCreateBusiness}
                className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-3"
              >
                <h2 className="text-base font-semibold text-white">Create Business Workspace</h2>
                <input
                  type="text"
                  required
                  minLength={2}
                  value={bizName}
                  onChange={(e) => setBizName(e.target.value)}
                  placeholder="Acme Support Desk"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
                <button
                  type="submit"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
                >
                  <Plus className="h-4 w-4" /> Create Business Workspace
                </button>
              </form>

              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
                <h2 className="text-base font-semibold text-white">Team Members (RBAC)</h2>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      await workspaceApi.addMember(activeId, memberEmail, "agent");
                      setMemberEmail("");
                      setMembers(await workspaceApi.members(activeId));
                      setBanner("Member added.");
                    } catch (err) {
                      setBanner(err instanceof Error ? err.message : "Could not add member.");
                    }
                  }}
                  className="flex gap-2"
                >
                  <input
                    type="email"
                    required
                    value={memberEmail}
                    onChange={(e) => setMemberEmail(e.target.value)}
                    placeholder="teammate@company.com"
                    className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white"
                  >
                    Invite Agent
                  </button>
                </form>
                <div className="space-y-2">
                  {members.map((m) => (
                    <div
                      key={m.id}
                      className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs"
                    >
                      <span>{m.user_email || m.user_id}</span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 capitalize">{m.role}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* CALLING */}
          {section === "calling" && activeId && (
            <div className="grid gap-6 lg:grid-cols-2">
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await workspaceApi.startOutboundCall(activeId, callPhone, callLang);
                    setCalls(await workspaceApi.calls(activeId));
                    setBanner("Outbound AI call initiated.");
                  } catch (err) {
                    setBanner(err instanceof Error ? err.message : "Outbound call failed.");
                  }
                }}
                className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-3"
              >
                <h2 className="text-base font-semibold text-white">Initiate Outbound AI Call</h2>
                <input
                  type="tel"
                  required
                  value={callPhone}
                  onChange={(e) => setCallPhone(e.target.value)}
                  placeholder="+919876543210"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
                <select
                  value={callLang}
                  onChange={(e) => setCallLang(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  <option value="en">English</option>
                  <option value="hi">Hindi</option>
                  <option value="hinglish">Hinglish</option>
                  <option value="bhojpuri">Bhojpuri</option>
                </select>
                <button
                  type="submit"
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
                >
                  Place AI Call (Twilio/Exotel)
                </button>
              </form>

              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    const res = await workspaceApi.testAi(activeId, aiTestMsg, "voice", callLang);
                    setAiTestReply(res.reply_text);
                  } catch (err) {
                    setAiTestReply(err instanceof Error ? err.message : "AI call test failed.");
                  }
                }}
                className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-3"
              >
                <h2 className="text-base font-semibold text-white">Test Shared AI Voice Brain</h2>
                <input
                  type="text"
                  required
                  value={aiTestMsg}
                  onChange={(e) => setAiTestMsg(e.target.value)}
                  placeholder="Say something in English, Hindi, Hinglish, or Bhojpuri..."
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white"
                >
                  Run LangGraph Voice Turn
                </button>
                {aiTestReply && (
                  <p className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs text-slate-200">
                    {aiTestReply}
                  </p>
                )}
              </form>
            </div>
          )}

          {/* WHATSAPP CHATS */}
          {section === "whatsapp" && activeId && (
            <div className="space-y-6">
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await workspaceApi.waConnect(activeId, {
                      phone_number_id: waPhoneId,
                      waba_id: waWabaId,
                      display_phone_number: waDisplayPhone,
                      verify_token: waVerifyToken,
                      access_token: waAccessToken,
                    });
                    setWaPhoneId("");
                    setWaWabaId("");
                    setWaDisplayPhone("");
                    setWaVerifyToken("");
                    setWaAccessToken("");
                    setBanner("Official Meta WhatsApp Cloud API account connected (encrypted at rest).");
                  } catch (err) {
                    setBanner(err instanceof Error ? err.message : "Failed to connect WhatsApp account.");
                  }
                }}
                className="grid gap-2 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 sm:grid-cols-6"
              >
                <input
                  type="text"
                  required
                  value={waPhoneId}
                  onChange={(e) => setWaPhoneId(e.target.value)}
                  placeholder="Phone Number ID"
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <input
                  type="text"
                  required
                  value={waWabaId}
                  onChange={(e) => setWaWabaId(e.target.value)}
                  placeholder="WABA ID"
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <input
                  type="text"
                  required
                  value={waDisplayPhone}
                  onChange={(e) => setWaDisplayPhone(e.target.value)}
                  placeholder="+919800000000"
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <input
                  type="text"
                  required
                  value={waVerifyToken}
                  onChange={(e) => setWaVerifyToken(e.target.value)}
                  placeholder="Verify Token"
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <input
                  type="password"
                  required
                  value={waAccessToken}
                  onChange={(e) => setWaAccessToken(e.target.value)}
                  placeholder="Meta Access Token"
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white"
                >
                  Connect Cloud API
                </button>
              </form>

              <div className="grid gap-6 lg:grid-cols-3">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
                <h2 className="text-sm font-semibold text-white">Conversations</h2>
                {conversations.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-xs space-y-2"
                  >
                    <button
                      onClick={async () => {
                        setSelectedConvId(c.id);
                        setMessages(await workspaceApi.waMessages(activeId, c.id));
                      }}
                      className="font-semibold text-indigo-300"
                    >
                      Chat {c.id.slice(0, 8)} ({c.status})
                    </button>
                    <div>
                      <button
                        onClick={async () => {
                          await workspaceApi.waTakeover(
                            activeId,
                            c.id,
                            c.status !== "human_takeover"
                          );
                          setConversations(await workspaceApi.waConversations(activeId));
                        }}
                        className="rounded bg-slate-800 px-2.5 py-1 text-[11px] text-white"
                      >
                        {c.status === "human_takeover" ? "Release to AI" : "Human Takeover"}
                      </button>
                    </div>
                  </div>
                ))}
              </div>

              <div className="lg:col-span-2 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
                <h2 className="text-sm font-semibold text-white">
                  Send Official WhatsApp Cloud API Message
                </h2>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      await workspaceApi.waSend(activeId, {
                        to_phone_e164: waToPhone,
                        message_type: "text",
                        text: waText,
                        conversation_id: selectedConvId,
                      });
                      setWaText("");
                      setBanner("WhatsApp message sent.");
                    } catch (err) {
                      setBanner(err instanceof Error ? err.message : "WhatsApp send failed.");
                    }
                  }}
                  className="flex flex-wrap gap-2"
                >
                  <input
                    type="tel"
                    required
                    value={waToPhone}
                    onChange={(e) => setWaToPhone(e.target.value)}
                    placeholder="+919876543210"
                    className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                  />
                  <input
                    type="text"
                    required
                    value={waText}
                    onChange={(e) => setWaText(e.target.value)}
                    placeholder="Type message..."
                    className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white"
                  >
                    Send
                  </button>
                </form>

                <div className="space-y-2">
                  {messages.map((m) => (
                    <div
                      key={m.id}
                      className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs"
                    >
                      <span className="font-semibold uppercase text-indigo-300">
                        {m.direction} ({m.status})
                      </span>
                      <p className="mt-1 text-slate-200">{m.body}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            </div>
          )}

          {/* CONTACTS */}
          {section === "contacts" && activeId && (
            <div className="space-y-6">
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await workspaceApi.createContact(activeId, {
                      full_name: newContactName,
                      phone_e164: newContactPhone,
                      language_pref: newContactLang,
                    });
                    setNewContactName("");
                    setNewContactPhone("");
                    setContacts(await workspaceApi.contacts(activeId));
                  } catch (err) {
                    setBanner(err instanceof Error ? err.message : "Failed to add contact.");
                  }
                }}
                className="flex flex-wrap gap-2 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
              >
                <input
                  type="text"
                  required
                  value={newContactName}
                  onChange={(e) => setNewContactName(e.target.value)}
                  placeholder="Contact Name"
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <input
                  type="tel"
                  required
                  value={newContactPhone}
                  onChange={(e) => setNewContactPhone(e.target.value)}
                  placeholder="+919876543210"
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <select
                  value={newContactLang}
                  onChange={(e) => setNewContactLang(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                >
                  <option value="en">English</option>
                  <option value="hi">Hindi</option>
                  <option value="hinglish">Hinglish</option>
                  <option value="bhojpuri">Bhojpuri</option>
                </select>
                <button
                  type="submit"
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
                >
                  Add Authorized Contact
                </button>
              </form>

              <div className="space-y-2">
                {contacts.map((c) => (
                  <div
                    key={c.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-white">{c.full_name}</p>
                      <p className="text-slate-400">
                        {c.phone_e164} • {c.language_pref}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button
                        onClick={async () => {
                          await workspaceApi.updateContact(activeId, c.id, {
                            consent_recording: !c.consent_recording,
                          });
                          setContacts(await workspaceApi.contacts(activeId));
                        }}
                        className="rounded bg-slate-800 px-2.5 py-1"
                      >
                        Recording Consent: {c.consent_recording ? "YES" : "NO"}
                      </button>
                      <button
                        onClick={async () => {
                          const exported = await workspaceApi.exportContact(activeId, c.id);
                          setBanner(`PII Export Ready: ${JSON.stringify(exported)}`);
                        }}
                        className="rounded bg-slate-800 px-2.5 py-1 text-indigo-300"
                      >
                        Export PII
                      </button>
                      <button
                        onClick={async () => {
                          await workspaceApi.eraseContact(activeId, c.id);
                          setContacts(await workspaceApi.contacts(activeId));
                          setBanner("Contact data permanently erased.");
                        }}
                        className="rounded bg-rose-900/60 px-2.5 py-1 text-rose-200"
                      >
                        Erase PII
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* AI SETTINGS */}
          {section === "ai_settings" && settings && activeId && (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                const updated = await workspaceApi.updateSettings(activeId, settings);
                setSettings(updated);
                setBanner("AI settings saved.");
              }}
              className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-4"
            >
              <div>
                <label className="block text-xs text-slate-400">Assistant Name</label>
                <input
                  type="text"
                  value={settings.assistant_name}
                  onChange={(e) => setSettings({ ...settings, assistant_name: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400">Default Language</label>
                <select
                  value={settings.default_language}
                  onChange={(e) => setSettings({ ...settings, default_language: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  <option value="en">English</option>
                  <option value="hi">Hindi</option>
                  <option value="hinglish">Hinglish</option>
                  <option value="bhojpuri">Bhojpuri</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400">AI Identity Disclosure</label>
                <input
                  type="text"
                  value={settings.ai_disclosure_text}
                  onChange={(e) =>
                    setSettings({ ...settings, ai_disclosure_text: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </div>
              <button
                type="submit"
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
              >
                Save AI Settings
              </button>
            </form>
          )}

          {/* MEMORY */}
          {section === "memory" && activeId && (
            <div className="space-y-4">
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await workspaceApi.addMemory(activeId, memoryInput);
                  setMemoryInput("");
                  setMemories(await workspaceApi.memories(activeId));
                }}
                className="flex gap-2 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
              >
                <input
                  type="text"
                  required
                  value={memoryInput}
                  onChange={(e) => setMemoryInput(e.target.value)}
                  placeholder="Add shared cross-channel memory fact..."
                  className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
                >
                  Save Memory
                </button>
              </form>
              <div className="space-y-2">
                {memories.map((m) => (
                  <div
                    key={m.id}
                    className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs"
                  >
                    <span className="rounded bg-slate-800 px-2 py-0.5 uppercase text-indigo-300">
                      {m.channel_source} • {m.memory_type}
                    </span>
                    <p className="mt-2 text-slate-200">{m.content}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* KNOWLEDGE BASE */}
          {section === "knowledge" && activeId && (
            <div className="space-y-6">
              <div className="grid gap-6 lg:grid-cols-2">
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    await workspaceApi.addKnowledgeText(activeId, kbTitle, kbContent);
                    setKbTitle("");
                    setKbContent("");
                    setKnowledge(await workspaceApi.knowledge(activeId));
                  }}
                  className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-3"
                >
                  <h2 className="text-sm font-semibold text-white">Add Knowledge Document</h2>
                  <input
                    type="text"
                    required
                    value={kbTitle}
                    onChange={(e) => setKbTitle(e.target.value)}
                    placeholder="Document Title (e.g. Pricing FAQ)"
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                  />
                  <textarea
                    required
                    rows={3}
                    value={kbContent}
                    onChange={(e) => setKbContent(e.target.value)}
                    placeholder="Paste policies, hours, pricing..."
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                  />
                  <button
                    type="submit"
                    className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
                  >
                    Ingest Text
                  </button>
                </form>

                <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
                  <h2 className="text-sm font-semibold text-white">Upload File &amp; Search RAG</h2>
                  <input
                    type="file"
                    accept=".txt,.md,.pdf,.json"
                    onChange={async (e) => {
                      const file = e.target.files?.[0];
                      if (!file) return;
                      await workspaceApi.uploadKnowledgeFile(activeId, file);
                      setKnowledge(await workspaceApi.knowledge(activeId));
                    }}
                    className="text-xs text-slate-300"
                  />
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      const res = await workspaceApi.searchKnowledge(activeId, kbSearchQuery);
                      setKbSearchResults(res.knowledge);
                    }}
                    className="flex gap-2 pt-2"
                  >
                    <input
                      type="text"
                      required
                      value={kbSearchQuery}
                      onChange={(e) => setKbSearchQuery(e.target.value)}
                      placeholder="Test RAG query..."
                      className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                    />
                    <button
                      type="submit"
                      className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white"
                    >
                      Search
                    </button>
                  </form>
                  {kbSearchResults.map((r) => (
                    <div key={r.id} className="rounded bg-slate-950 p-2 text-xs text-emerald-200">
                      {r.title}: {r.content}
                    </div>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                {knowledge.map((doc) => (
                  <div
                    key={doc.id}
                    className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs"
                  >
                    <p className="font-semibold text-white">
                      {doc.title} (Chunk #{doc.chunk_index})
                    </p>
                    <p className="mt-1 text-slate-300">{doc.content}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* CALL HISTORY */}
          {section === "call_history" && activeId && (
            <div className="space-y-3">
              {calls.map((call) => (
                <div
                  key={call.id}
                  className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-white">
                      {call.direction.toUpperCase()} • {call.from_number} → {call.to_number}
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5">{call.status}</span>
                  </div>
                  {call.summary && <p className="text-slate-300">{call.summary}</p>}
                  <div className="flex gap-2">
                    <button
                      onClick={async () =>
                        setSelectedTranscript(await workspaceApi.callTranscript(activeId, call.id))
                      }
                      className="rounded bg-slate-800 px-3 py-1 text-indigo-300"
                    >
                      View Transcript
                    </button>
                    {!call.transferred_to_human && (
                      <button
                        onClick={async () => {
                          await workspaceApi.transferCall(activeId, call.id);
                          setCalls(await workspaceApi.calls(activeId));
                        }}
                        className="rounded bg-amber-900/50 px-3 py-1 text-amber-200"
                      >
                        Transfer to Human
                      </button>
                    )}
                  </div>
                </div>
              ))}
              {selectedTranscript.length > 0 && (
                <div className="rounded-xl border border-indigo-500/30 bg-slate-900 p-4 text-xs space-y-1.5">
                  <p className="font-semibold text-indigo-300">Selected Call Transcript</p>
                  {selectedTranscript.map((t) => (
                    <p key={t.id} className="text-slate-300">
                      <strong className="uppercase">{t.speaker}:</strong> {t.text}
                    </p>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* ANALYTICS */}
          {section === "analytics" && overview && (
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <p className="text-xs text-slate-400">Total Call Duration (sec)</p>
                <p className="mt-2 text-2xl font-bold text-white">
                  {overview.call_duration_seconds}
                </p>
              </div>
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <p className="text-xs text-slate-400">Shared Memory Items</p>
                <p className="mt-2 text-2xl font-bold text-white">{overview.memory_items}</p>
              </div>
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                <p className="text-xs text-slate-400">Knowledge Chunks Indexed</p>
                <p className="mt-2 text-2xl font-bold text-white">{overview.knowledge_chunks}</p>
              </div>
            </div>
          )}

          {/* SUBSCRIPTION */}
          {section === "subscription" && subscription && activeId && (
            <div className="space-y-6">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                <p className="text-xs uppercase text-indigo-400">Current Plan</p>
                <h2 className="mt-1 text-xl font-bold capitalize text-white">
                  {subscription.plan_tier.replace("_", " ")} ({subscription.status})
                </h2>
                <p className="mt-2 text-xs text-slate-300">
                  Voice Minutes: {subscription.monthly_voice_minutes_used} /{" "}
                  {subscription.monthly_voice_minutes_limit} | WhatsApp Messages:{" "}
                  {subscription.monthly_whatsapp_messages_used} /{" "}
                  {subscription.monthly_whatsapp_messages_limit}
                </p>
              </div>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {plans.map((p) => (
                  <div
                    key={p.tier}
                    className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-2"
                  >
                    <p className="font-semibold text-white">{p.name}</p>
                    <p className="text-lg font-bold text-indigo-300">INR {p.monthly_price_inr}/mo</p>
                    <p className="text-xs text-slate-400">
                      {p.voice_minutes} voice mins • {p.whatsapp_messages} WhatsApp msgs
                    </p>
                    <button
                      onClick={async () => {
                        try {
                          await workspaceApi.checkoutPlan(activeId, p.tier);
                          setSubscription(await workspaceApi.subscription(activeId));
                        } catch (err) {
                          setBanner(err instanceof Error ? err.message : "Checkout failed.");
                        }
                      }}
                      className="mt-2 w-full rounded-lg bg-indigo-600 py-1.5 text-xs font-semibold text-white"
                    >
                      Select {p.name}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* SECURITY SETTINGS */}
          {section === "security" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await authApi.changePassword(currPw, newPw);
                    setCurrPw("");
                    setNewPw("");
                    setBanner("Password updated successfully.");
                  } catch (err) {
                    setBanner(err instanceof Error ? err.message : "Password change failed.");
                  }
                }}
                className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-3"
              >
                <h2 className="text-base font-semibold text-white">Change Password</h2>
                <input
                  type="password"
                  required
                  value={currPw}
                  onChange={(e) => setCurrPw(e.target.value)}
                  placeholder="Current Password"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <input
                  type="password"
                  required
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                  placeholder="New Strong Password"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
                >
                  Update Password
                </button>
              </form>

              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-2">
                <h2 className="text-base font-semibold text-white">Recent Audit Logs</h2>
                <div className="max-h-64 space-y-1.5 overflow-y-auto text-xs">
                  {auditLogs.map((log) => (
                    <div
                      key={log.id}
                      className="flex justify-between rounded bg-slate-950 px-3 py-1.5 text-slate-300"
                    >
                      <span>{log.action}</span>
                      <span className="text-slate-500">{log.ip_address || "internal"}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
