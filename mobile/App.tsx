import React, { useEffect, useState } from "react";
import { StatusBar } from "react-native";

import { AuthScreen } from "./src/screens/AuthScreen";
import { DashboardScreen } from "./src/screens/DashboardScreen";
import { getToken } from "./src/services/api";

export default function App() {
  const [authenticated, setAuthenticated] = useState(false);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    getToken().then((token) => {
      setAuthenticated(Boolean(token));
      setChecked(true);
    });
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
