import React, { useCallback, useEffect, useState } from "react";
import {
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";

import {
  CallItem,
  clearToken,
  ContactItem,
  mobileApi,
  WhatsappConversation,
  Workspace,
} from "../services/api";
import { registerAndroidPushNotifications } from "../services/notifications";

interface Props {
  onLoggedOut: () => void;
}

type Tab = "overview" | "calls" | "whatsapp" | "contacts";

export function DashboardScreen({ onLoggedOut }: Props) {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWs, setActiveWs] = useState<Workspace | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [overview, setOverview] = useState<Record<string, number | string>>({});
  const [calls, setCalls] = useState<CallItem[]>([]);
  const [chats, setChats] = useState<WhatsappConversation[]>([]);
  const [contacts, setContacts] = useState<ContactItem[]>([]);
  const [pushStatus, setPushStatus] = useState<string>("Checking permissions...");
  const [refreshing, setRefreshing] = useState(false);

  const loadWorkspaceData = useCallback(async (wsId: string) => {
    const [ov, cList, chatList, ctList] = await Promise.all([
      mobileApi.overview(wsId),
      mobileApi.calls(wsId),
      mobileApi.conversations(wsId),
      mobileApi.contacts(wsId),
    ]);
    setOverview(ov);
    setCalls(cList);
    setChats(chatList);
    setContacts(ctList);
  }, []);

  const init = useCallback(async () => {
    setRefreshing(true);
    try {
      const wsList = await mobileApi.workspaces();
      setWorkspaces(wsList);
      const selected = wsList[0] || null;
      setActiveWs(selected);
      if (selected) {
        await loadWorkspaceData(selected.id);
      }
      const token = await registerAndroidPushNotifications();
      setPushStatus(token ? "FCM/Android Push Active" : "Push Permission Pending");
    } finally {
      setRefreshing(false);
    }
  }, [loadWorkspaceData]);

  useEffect(() => {
    init();
  }, [init]);

  async function handleSwitchWorkspace(ws: Workspace) {
    setActiveWs(ws);
    await loadWorkspaceData(ws.id);
  }

  async function handleLogout() {
    await clearToken();
    onLoggedOut();
  }

  return (
    <View style={styles.root}>
      <View style={styles.header}>
        <View>
          <Text style={styles.title}>AI Connect Mobile</Text>
          <Text style={styles.meta}>
            {activeWs ? `${activeWs.name} (${activeWs.mode})` : "No Workspace"} • {pushStatus}
          </Text>
        </View>
        <TouchableOpacity onPress={handleLogout} style={styles.logoutBtn}>
          <Text style={styles.logoutText}>Sign Out</Text>
        </TouchableOpacity>
      </View>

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
        {(["overview", "calls", "whatsapp", "contacts"] as Tab[]).map((item) => (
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
          <View style={styles.grid}>
            <View style={styles.card}>
              <Text style={styles.cardLabel}>Calls</Text>
              <Text style={styles.cardValue}>{String(overview.calls ?? 0)}</Text>
            </View>
            <View style={styles.card}>
              <Text style={styles.cardLabel}>WhatsApp Messages</Text>
              <Text style={styles.cardValue}>{String(overview.whatsapp_messages ?? 0)}</Text>
            </View>
            <View style={styles.card}>
              <Text style={styles.cardLabel}>Authorized Contacts</Text>
              <Text style={styles.cardValue}>{String(overview.contacts ?? 0)}</Text>
            </View>
            <View style={styles.card}>
              <Text style={styles.cardLabel}>Human Takeovers</Text>
              <Text style={styles.cardValue}>{String(overview.human_takeovers_active ?? 0)}</Text>
            </View>
          </View>
        ) : null}

        {tab === "calls"
          ? calls.map((call) => (
              <View key={call.id} style={styles.listCard}>
                <Text style={styles.listTitle}>
                  {call.direction.toUpperCase()} • {call.from_number} → {call.to_number}
                </Text>
                <Text style={styles.listSub}>
                  Status: {call.status} | Language: {call.language}
                </Text>
                {call.summary ? <Text style={styles.listSummary}>{call.summary}</Text> : null}
                {!call.transferred_to_human && activeWs ? (
                  <TouchableOpacity
                    style={styles.actionBtn}
                    onPress={async () => {
                      await mobileApi.transferCall(activeWs.id, call.id);
                      await loadWorkspaceData(activeWs.id);
                    }}
                  >
                    <Text style={styles.actionText}>Transfer to Human</Text>
                  </TouchableOpacity>
                ) : null}
              </View>
            ))
          : null}

        {tab === "whatsapp"
          ? chats.map((chat) => (
              <View key={chat.id} style={styles.listCard}>
                <Text style={styles.listTitle}>Conversation {chat.id.slice(0, 8)}</Text>
                <Text style={styles.listSub}>
                  Status: {chat.status} | Lang: {chat.language}
                </Text>
                {activeWs ? (
                  <TouchableOpacity
                    style={styles.actionBtn}
                    onPress={async () => {
                      const shouldTakeover = chat.status !== "human_takeover";
                      await mobileApi.toggleTakeover(activeWs.id, chat.id, shouldTakeover);
                      await loadWorkspaceData(activeWs.id);
                    }}
                  >
                    <Text style={styles.actionText}>
                      {chat.status === "human_takeover"
                        ? "Release Back to AI"
                        : "Enable Human Takeover"}
                    </Text>
                  </TouchableOpacity>
                ) : null}
              </View>
            ))
          : null}

        {tab === "contacts"
          ? contacts.map((ct) => (
              <View key={ct.id} style={styles.listCard}>
                <Text style={styles.listTitle}>{ct.full_name}</Text>
                <Text style={styles.listSub}>
                  {ct.phone_e164} • {ct.language_pref}
                </Text>
                <Text style={styles.listSummary}>
                  Voice Consent: {ct.consent_voice ? "Yes" : "No"} | WhatsApp Consent:{" "}
                  {ct.consent_whatsapp ? "Yes" : "No"}
                </Text>
              </View>
            ))
          : null}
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
    paddingBottom: 12,
  },
  title: { color: "#ffffff", fontSize: 20, fontWeight: "700" },
  meta: { color: "#94a3b8", fontSize: 12, marginTop: 2 },
  logoutBtn: {
    borderColor: "#334155",
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  logoutText: { color: "#e2e8f0", fontSize: 12 },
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
  tabs: { flexDirection: "row", paddingHorizontal: 16, gap: 6, marginBottom: 12 },
  tabBtn: {
    flex: 1,
    backgroundColor: "#0f172a",
    paddingVertical: 8,
    borderRadius: 8,
    alignItems: "center",
  },
  tabBtnActive: { backgroundColor: "#4f46e5" },
  tabText: { color: "#ffffff", fontSize: 11, fontWeight: "700" },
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
  actionBtn: {
    marginTop: 10,
    backgroundColor: "#1e293b",
    borderRadius: 8,
    paddingVertical: 8,
    alignItems: "center",
  },
  actionText: { color: "#a5b4fc", fontSize: 12, fontWeight: "600" },
});
