import React, { useState } from "react";
import {
  ActivityIndicator,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

import {
  API_URL,
  isProductionBackendConfigured,
  mobileApi,
  saveAuthSession,
} from "../services/api";

interface Props {
  onAuthenticated: () => void;
}

export function AuthScreen({ onAuthenticated }: Props) {
  const [isRegister, setIsRegister] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit() {
    setError(null);
    setLoading(true);
    try {
      const res = isRegister
        ? await mobileApi.register(fullName.trim(), email.trim(), password)
        : await mobileApi.login(email.trim(), password);
      await saveAuthSession(res);
      onAuthenticated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <View style={styles.container}>
      <Text style={styles.brand}>AI Connect</Text>
      <Text style={styles.subtitle}>
        {isRegister ? "Create Personal & Business AI Account" : "Sign in to your AI workspaces"}
      </Text>
      <Text style={styles.endpointHint}>
        Backend: {isProductionBackendConfigured() ? "Railway HTTPS" : "Local/Custom"} ({API_URL})
      </Text>

      {error ? <Text style={styles.error}>{error}</Text> : null}

      {isRegister ? (
        <TextInput
          style={styles.input}
          placeholder="Full Name"
          placeholderTextColor="#64748b"
          value={fullName}
          onChangeText={setFullName}
        />
      ) : null}

      <TextInput
        style={styles.input}
        placeholder="Email"
        placeholderTextColor="#64748b"
        autoCapitalize="none"
        keyboardType="email-address"
        value={email}
        onChangeText={setEmail}
      />

      <TextInput
        style={styles.input}
        placeholder="Password"
        placeholderTextColor="#64748b"
        secureTextEntry
        value={password}
        onChangeText={setPassword}
      />

      <TouchableOpacity style={styles.button} onPress={handleSubmit} disabled={loading}>
        {loading ? (
          <ActivityIndicator color="#ffffff" />
        ) : (
          <Text style={styles.buttonText}>{isRegister ? "Register" : "Sign In"}</Text>
        )}
      </TouchableOpacity>

      <TouchableOpacity onPress={() => setIsRegister((prev) => !prev)}>
        <Text style={styles.toggle}>
          {isRegister ? "Already have an account? Sign In" : "New to AI Connect? Create account"}
        </Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#070b14",
    justifyContent: "center",
    padding: 24,
  },
  brand: { fontSize: 28, fontWeight: "700", color: "#ffffff", marginBottom: 6 },
  subtitle: { fontSize: 14, color: "#94a3b8", marginBottom: 6 },
  endpointHint: { fontSize: 11, color: "#64748b", marginBottom: 20 },
  error: { color: "#fda4af", marginBottom: 12, fontSize: 13 },
  input: {
    backgroundColor: "#0f172a",
    borderColor: "#1e293b",
    borderWidth: 1,
    borderRadius: 10,
    color: "#ffffff",
    paddingHorizontal: 14,
    paddingVertical: 12,
    marginBottom: 12,
  },
  button: {
    backgroundColor: "#4f46e5",
    borderRadius: 10,
    paddingVertical: 14,
    alignItems: "center",
    marginTop: 6,
  },
  buttonText: { color: "#ffffff", fontWeight: "600", fontSize: 15 },
  toggle: { color: "#818cf8", textAlign: "center", marginTop: 18, fontSize: 13 },
});
