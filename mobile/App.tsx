import React, { useEffect, useState } from "react";
import { StatusBar } from "react-native";

import { AuthScreen } from "./src/screens/AuthScreen";
import { DashboardScreen } from "./src/screens/DashboardScreen";
import { clearAuthSession, getToken, mobileApi } from "./src/services/api";

export default function App() {
  const [authenticated, setAuthenticated] = useState(false);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    async function bootstrapAuth() {
      const token = await getToken();
      if (!token) {
        setAuthenticated(false);
        setChecked(true);
        return;
      }
      try {
        await mobileApi.me();
        setAuthenticated(true);
      } catch {
        await clearAuthSession();
        setAuthenticated(false);
      } finally {
        setChecked(true);
      }
    }
    bootstrapAuth();
  }, []);

  if (!checked) return null;

  return (
    <>
      <StatusBar barStyle="light-content" backgroundColor="#070b14" />
      {authenticated ? (
        <DashboardScreen onLoggedOut={() => setAuthenticated(false)} />
      ) : (
        <AuthScreen onAuthenticated={() => setAuthenticated(true)} />
      )}
    </>
  );
}
