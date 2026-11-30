import React, { useCallback, useEffect, useState } from "react";
import {
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

import {
  ApiError,
  CallItem,
  CallTranscriptItem,
  clearAuthSession,
  ContactItem,
  getSavedWorkspaceId,
  getToken,
  getVoiceStreamWsUrl,
  getWorkspaceEventsWsUrl,
  MemoryItem,
  mobileApi,
  setSavedWorkspaceId,
  WhatsappConversation,
  WhatsappMessageItem,
  Workspace,
  WS_URL,
} from "../services/api";
import { registerAndroidPushNotifications } from "../services/notifications";

interface Props {
  onLoggedOut: () => void;
}

type Tab = "overview" | "calls" | "whatsapp" | "contacts" | "memory";

export function DashboardScreen({ onLoggedOut }: Props) {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWs, setActiveWs] = useState<Workspace | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [overview, setOverview] = useState<Record<string, number | string>>({});
  const [calls, setCalls] = useState<CallItem[]>([]);
  const [selectedTranscript, setSelectedTranscript] = useState<CallTranscriptItem[]>([]);
  const [chats, setChats] = useState<WhatsappConversation[]>([]);
  const [chatMessages, setChatMessages] = useState<WhatsappMessageItem[]>([]);
  const [selectedConvId, setSelectedConvId] = useState<string | null>(null);
  const [contacts, setContacts] = useState<ContactItem[]>([]);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [pushStatus, setPushStatus] = useState<string>("Checking push...");
  const [wsConnected, setWsConnected] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  // Action inputs
  const [outboundPhone, setOutboundPhone] = useState("");
  const [waPhone, setWaPhone] = useState("");
  const [waText, setWaText] = useState("");
  const [newContactName, setNewContactName] = useState("");
  const [newContactPhone, setNewContactPhone] = useState("");
  const [newMemoryText, setNewMemoryText] = useState("");

  const handleAuthFailure = useCallback(
    async (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) {
        await clearAuthSession();
        onLoggedOut();
        return true;
      }
      setStatusMessage(err instanceof Error ? err.message : "Operation failed");
      return false;
    },
    [onLoggedOut]
  );

  const loadWorkspaceData = useCallback(
    async (wsId: string) => {
      try {
        const [ov, cList, chatList, ctList, memList] = await Promise.all([
          mobileApi.overview(wsId),
          mobileApi.calls(wsId),
          mobileApi.conversations(wsId),
          mobileApi.contacts(wsId),
          mobileApi.memories(wsId),
        ]);
        setOverview(ov);
        setCalls(cList);
        setChats(chatList);
        setContacts(ctList);
        setMemories(memList);
      } catch (err) {
        await handleAuthFailure(err);
      }
    },
    [handleAuthFailure]
  );

  const init = useCallback(async () => {
    setRefreshing(true);
    try {
      const wsList = await mobileApi.workspaces();
      setWorkspaces(wsList);
      const savedId = await getSavedWorkspaceId();
      const selected = wsList.find((w) => w.id === savedId) || wsList[0] || null;
      setActiveWs(selected);
      if (selected) {
        await setSavedWorkspaceId(selected.id);
        await loadWorkspaceData(selected.id);
      }
      const pushRes = await registerAndroidPushNotifications();
      setPushStatus(pushRes.statusLabel);
    } catch (err) {
      await handleAuthFailure(err);
    } finally {
      setRefreshing(false);
    }
  }, [loadWorkspaceData, handleAuthFailure]);

  useEffect(() => {
    init();
  }, [init]);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let active = true;

    async function connectWs() {
      if (!activeWs) return;
      const token = await getToken();
      if (!token || !active) return;
      ws = new WebSocket(getWorkspaceEventsWsUrl(activeWs.id, token));
      ws.onopen = () => active && setWsConnected(true);
      ws.onclose = () => active && setWsConnected(false);
      ws.onerror = () => active && setWsConnected(false);
      ws.onmessage = () => {
        if (active && activeWs) {
          loadWorkspaceData(activeWs.id);
        }
      };
    }
    connectWs();
    return () => {
      active = false;
      ws?.close();
    };
  }, [activeWs, loadWorkspaceData]);

  async function handleSwitchWorkspace(ws: Workspace) {
    setActiveWs(ws);
    setSelectedTranscript([]);
    setChatMessages([]);
    setSelectedConvId(null);
    await setSavedWorkspaceId(ws.id);
    await loadWorkspaceData(ws.id);
  }

  async function handleLogout() {
    await mobileApi.logout();
    onLoggedOut();
  }

  return (
    <View style={styles.root}>
      <View style={styles.header}>
        <View style={{ flex: 1, paddingRight: 8 }}>
          <Text style={styles.title}>AI Connect Mobile</Text>
          <Text style={styles.meta}>
            {activeWs ? `${activeWs.name} (${activeWs.mode})` : "No Workspace"} • {pushStatus} •{" "}
            {wsConnected ? "Live WS" : "WS Offline"}
          </Text>
        </View>
        <TouchableOpacity onPress={handleLogout} style={styles.logoutBtn}>
          <Text style={styles.logoutText}>Sign Out</Text>
        </TouchableOpacity>
      </View>

      {statusMessage ? (
        <TouchableOpacity onPress={() => setStatusMessage(null)} style={styles.banner}>
          <Text style={styles.bannerText}>{statusMessage}</Text>
        </TouchableOpacity>
      ) : null}

      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.wsBar}>
        {workspaces.map((ws) => (
          <TouchableOpacity
            key={ws.id}
            onPress={() => handleSwitchWorkspace(ws)}
            style={[styles.wsChip, activeWs?.id === ws.id && styles.wsChipActive]}
          >
            <Text style={styles.wsChipText}>
              {ws.name} ({ws.mode})
            </Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      <View style={styles.tabs}>
        {(["overview", "calls", "whatsapp", "contacts", "memory"] as Tab[]).map((item) => (
          <TouchableOpacity
            key={item}
            onPress={() => setTab(item)}
            style={[styles.tabBtn, tab === item && styles.tabBtnActive]}
          >
            <Text style={styles.tabText}>{item.toUpperCase()}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <ScrollView
        style={styles.body}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={() => activeWs && loadWorkspaceData(activeWs.id)}
          />
        }
      >
        {tab === "overview" ? (
          <View>
            <View style={styles.grid}>
              <View style={styles.card}>
                <Text style={styles.cardLabel}>Calls</Text>
                <Text style={styles.cardValue}>{String(overview.calls ?? 0)}</Text>
              </View>
              <View style={styles.card}>
                <Text style={styles.cardLabel}>WhatsApp Msgs</Text>
                <Text style={styles.cardValue}>{String(overview.whatsapp_messages ?? 0)}</Text>
              </View>
              <View style={styles.card}>
                <Text style={styles.cardLabel}>Contacts</Text>
                <Text style={styles.cardValue}>{String(overview.contacts ?? 0)}</Text>
              </View>
              <View style={styles.card}>
                <Text style={styles.cardLabel}>AI Memories</Text>
                <Text style={styles.cardValue}>{String(overview.memory_items ?? 0)}</Text>
              </View>
            </View>
            <View style={[styles.listCard, { marginTop: 12 }]}>
              <Text style={styles.listTitle}>Voice &amp; Realtime WebSocket</Text>
              <Text style={styles.listSub}>WS Base: {WS_URL}</Text>
              <Text style={styles.listSummary}>
                Voice audio stream endpoint template: {getVoiceStreamWsUrl("<call_id>")}
              </Text>
            </View>
          </View>
        ) : null}

        {tab === "calls" && activeWs ? (
          <View>
            <View style={styles.listCard}>
              <Text style={styles.listTitle}>Start Outbound AI Call</Text>
              <TextInput
                style={styles.input}
                placeholder="+919876543210"
                placeholderTextColor="#64748b"
                value={outboundPhone}
                onChangeText={setOutboundPhone}
              />
              <TouchableOpacity
                style={styles.primaryBtn}
                onPress={async () => {
                  if (!outboundPhone.trim()) return;
                  try {
                    await mobileApi.startOutboundCall(activeWs.id, outboundPhone.trim());
                    setOutboundPhone("");
                    await loadWorkspaceData(activeWs.id);
                    setStatusMessage("Outbound call initiated.");
                  } catch (err) {
                    await handleAuthFailure(err);
                  }
                }}
              >
                <Text style={styles.primaryBtnText}>Place AI Call</Text>
              </TouchableOpacity>
            </View>

            {calls.map((call) => (
              <View key={call.id} style={styles.listCard}>
                <Text style={styles.listTitle}>
                  {call.direction.toUpperCase()} • {call.from_number} → {call.to_number}
                </Text>
                <Text style={styles.listSub}>
                  Status: {call.status} | Lang: {call.language}
                </Text>
                {call.summary ? <Text style={styles.listSummary}>{call.summary}</Text> : null}
                <View style={styles.rowActions}>
                  <TouchableOpacity
                    style={[styles.actionBtn, { flex: 1 }]}
                    onPress={async () => {
                      try {
                        setSelectedTranscript(
                          await mobileApi.callTranscript(activeWs.id, call.id)
                        );
                      } catch (err) {
                        await handleAuthFailure(err);
                      }
                    }}
                  >
                    <Text style={styles.actionText}>View Transcript</Text>
                  </TouchableOpacity>
                  {!call.transferred_to_human ? (
                    <TouchableOpacity
                      style={[styles.actionBtn, { flex: 1 }]}
                      onPress={async () => {
                        try {
                          await mobileApi.transferCall(activeWs.id, call.id);
                          await loadWorkspaceData(activeWs.id);
                        } catch (err) {
                          await handleAuthFailure(err);
                        }
                      }}
                    >
                      <Text style={styles.actionText}>Transfer Human</Text>
                    </TouchableOpacity>
                  ) : null}
                </View>
              </View>
            ))}

            {selectedTranscript.length > 0 ? (
              <View style={styles.listCard}>
                <Text style={styles.listTitle}>Call Transcript</Text>
                {selectedTranscript.map((line) => (
                  <Text key={line.id} style={styles.listSummary}>
                    {line.speaker.toUpperCase()}: {line.text}
                  </Text>
                ))}
              </View>
            ) : null}
          </View>
        ) : null}

        {tab === "whatsapp" && activeWs ? (
          <View>
            <View style={styles.listCard}>
              <Text style={styles.listTitle}>Send Official WhatsApp Message</Text>
              <TextInput
                style={styles.input}
                placeholder="Recipient +919876543210"
                placeholderTextColor="#64748b"
                value={waPhone}
                onChangeText={setWaPhone}
              />
              <TextInput
                style={styles.input}
                placeholder="Message text..."
                placeholderTextColor="#64748b"
                value={waText}
                onChangeText={setWaText}
              />
              <TouchableOpacity
                style={styles.primaryBtn}
                onPress={async () => {
                  if (!waPhone.trim() || !waText.trim()) return;
                  try {
                    await mobileApi.sendWhatsappText(
                      activeWs.id,
                      waPhone.trim(),
                      waText.trim(),
                      selectedConvId || undefined
                    );
                    setWaText("");
                    if (selectedConvId) {
                      setChatMessages(
                        await mobileApi.conversationMessages(activeWs.id, selectedConvId)
                      );
                    }
                    setStatusMessage("WhatsApp message sent.");
                  } catch (err) {
                    await handleAuthFailure(err);
                  }
                }}
              >
                <Text style={styles.primaryBtnText}>Send WhatsApp Message</Text>
              </TouchableOpacity>
            </View>

            {chats.map((chat) => (
              <View key={chat.id} style={styles.listCard}>
                <Text style={styles.listTitle}>Conversation {chat.id.slice(0, 8)}</Text>
                <Text style={styles.listSub}>
                  Status: {chat.status} | Lang: {chat.language}
                </Text>
                <View style={styles.rowActions}>
                  <TouchableOpacity
                    style={[styles.actionBtn, { flex: 1 }]}
                    onPress={async () => {
                      setSelectedConvId(chat.id);
                      setChatMessages(await mobileApi.conversationMessages(activeWs.id, chat.id));
                    }}
                  >
                    <Text style={styles.actionText}>View Messages</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.actionBtn, { flex: 1 }]}
                    onPress={async () => {
                      const shouldTakeover = chat.status !== "human_takeover";
                      await mobileApi.toggleTakeover(activeWs.id, chat.id, shouldTakeover);
                      await loadWorkspaceData(activeWs.id);
                    }}
                  >
                    <Text style={styles.actionText}>
                      {chat.status === "human_takeover" ? "Release AI" : "Human Takeover"}
                    </Text>
                  </TouchableOpacity>
                </View>
              </View>
            ))}

            {chatMessages.map((msg) => (
              <View key={msg.id} style={styles.listCard}>
                <Text style={styles.listSub}>
                  {msg.direction.toUpperCase()} ({msg.status})
                </Text>
                <Text style={styles.listSummary}>{msg.body}</Text>
              </View>
            ))}
          </View>
        ) : null}

        {tab === "contacts" && activeWs ? (
          <View>
            <View style={styles.listCard}>
              <Text style={styles.listTitle}>Add Authorized Contact</Text>
              <TextInput
                style={styles.input}
                placeholder="Full Name"
                placeholderTextColor="#64748b"
                value={newContactName}
                onChangeText={setNewContactName}
              />
              <TextInput
                style={styles.input}
                placeholder="Phone E.164 (+919876543210)"
                placeholderTextColor="#64748b"
                value={newContactPhone}
                onChangeText={setNewContactPhone}
              />
              <TouchableOpacity
                style={styles.primaryBtn}
                onPress={async () => {
                  if (!newContactName.trim() || !newContactPhone.trim()) return;
                  try {
                    await mobileApi.createContact(
                      activeWs.id,
                      newContactName.trim(),
                      newContactPhone.trim()
                    );
                    setNewContactName("");
                    setNewContactPhone("");
                    await loadWorkspaceData(activeWs.id);
                  } catch (err) {
                    await handleAuthFailure(err);
                  }
                }}
              >
                <Text style={styles.primaryBtnText}>Save Contact</Text>
              </TouchableOpacity>
            </View>

            {contacts.map((ct) => (
              <View key={ct.id} style={styles.listCard}>
                <Text style={styles.listTitle}>{ct.full_name}</Text>
                <Text style={styles.listSub}>
                  {ct.phone_e164} • {ct.language_pref}
                </Text>
                <Text style={styles.listSummary}>
                  Voice: {ct.consent_voice ? "Yes" : "No"} | WhatsApp:{" "}
                  {ct.consent_whatsapp ? "Yes" : "No"} | Recording:{" "}
                  {ct.consent_recording ? "Yes" : "No"}
                </Text>
                <TouchableOpacity
                  style={styles.actionBtn}
                  onPress={async () => {
                    await mobileApi.updateContactConsent(activeWs.id, ct.id, {
                      consent_recording: !ct.consent_recording,
                    });
                    await loadWorkspaceData(activeWs.id);
                  }}
                >
                  <Text style={styles.actionText}>
                    Toggle Recording Consent ({ct.consent_recording ? "ON" : "OFF"})
                  </Text>
                </TouchableOpacity>
              </View>
            ))}
          </View>
        ) : null}

        {tab === "memory" && activeWs ? (
          <View>
            <View style={styles.listCard}>
              <Text style={styles.listTitle}>Add Shared AI Memory</Text>
              <TextInput
                style={styles.input}
                placeholder="Shared contact or workspace fact..."
                placeholderTextColor="#64748b"
                value={newMemoryText}
                onChangeText={setNewMemoryText}
              />
              <TouchableOpacity
                style={styles.primaryBtn}
                onPress={async () => {
                  if (!newMemoryText.trim()) return;
                  try {
                    await mobileApi.addMemory(activeWs.id, newMemoryText.trim());
                    setNewMemoryText("");
                    await loadWorkspaceData(activeWs.id);
                  } catch (err) {
                    await handleAuthFailure(err);
                  }
                }}
              >
                <Text style={styles.primaryBtnText}>Save Memory</Text>
              </TouchableOpacity>
            </View>

            {memories.map((mem) => (
              <View key={mem.id} style={styles.listCard}>
                <Text style={styles.listSub}>
                  {mem.channel_source.toUpperCase()} • {mem.memory_type}
                </Text>
                <Text style={styles.listSummary}>{mem.content}</Text>
              </View>
            ))}
          </View>
        ) : null}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: "#070b14", paddingTop: 48 },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 16,
    paddingBottom: 10,
  },
  title: { color: "#ffffff", fontSize: 20, fontWeight: "700" },
  meta: { color: "#94a3b8", fontSize: 11, marginTop: 2 },
  logoutBtn: {
    borderColor: "#334155",
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  logoutText: { color: "#e2e8f0", fontSize: 12 },
  banner: {
    marginHorizontal: 16,
    marginBottom: 8,
    backgroundColor: "#1e1b4b",
    borderColor: "#6366f1",
    borderWidth: 1,
    borderRadius: 8,
    padding: 10,
  },
  bannerText: { color: "#e0e7ff", fontSize: 12 },
  wsBar: { maxHeight: 44, paddingHorizontal: 16, marginBottom: 10 },
  wsChip: {
    backgroundColor: "#0f172a",
    borderColor: "#1e293b",
    borderWidth: 1,
    borderRadius: 20,
    paddingHorizontal: 14,
    paddingVertical: 8,
    marginRight: 8,
  },
  wsChipActive: { backgroundColor: "#312e81", borderColor: "#6366f1" },
  wsChipText: { color: "#e2e8f0", fontSize: 12, fontWeight: "600" },
  tabs: { flexDirection: "row", paddingHorizontal: 16, gap: 4, marginBottom: 12 },
  tabBtn: {
    flex: 1,
    backgroundColor: "#0f172a",
    paddingVertical: 8,
    borderRadius: 8,
    alignItems: "center",
  },
  tabBtnActive: { backgroundColor: "#4f46e5" },
  tabText: { color: "#ffffff", fontSize: 10, fontWeight: "700" },
  body: { flex: 1, paddingHorizontal: 16 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  card: {
    width: "48%",
    backgroundColor: "#0f172a",
    borderColor: "#1e293b",
    borderWidth: 1,
    borderRadius: 12,
    padding: 14,
  },
  cardLabel: { color: "#94a3b8", fontSize: 12 },
  cardValue: { color: "#ffffff", fontSize: 24, fontWeight: "700", marginTop: 4 },
  listCard: {
    backgroundColor: "#0f172a",
    borderColor: "#1e293b",
    borderWidth: 1,
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
  },
  listTitle: { color: "#ffffff", fontWeight: "600", fontSize: 14 },
  listSub: { color: "#94a3b8", fontSize: 12, marginTop: 4 },
  listSummary: { color: "#cbd5e1", fontSize: 12, marginTop: 6 },
  input: {
    backgroundColor: "#020617",
    borderColor: "#1e293b",
    borderWidth: 1,
    borderRadius: 8,
    color: "#ffffff",
    paddingHorizontal: 12,
    paddingVertical: 10,
    marginTop: 8,
    fontSize: 13,
  },
  primaryBtn: {
    marginTop: 10,
    backgroundColor: "#4f46e5",
    borderRadius: 8,
    paddingVertical: 10,
    alignItems: "center",
  },
  primaryBtnText: { color: "#ffffff", fontSize: 12, fontWeight: "600" },
  rowActions: { flexDirection: "row", gap: 8, marginTop: 8 },
  actionBtn: {
    marginTop: 8,
    backgroundColor: "#1e293b",
    borderRadius: 8,
    paddingVertical: 8,
    alignItems: "center",
  },
  actionText: { color: "#a5b4fc", fontSize: 12, fontWeight: "600" },
});
