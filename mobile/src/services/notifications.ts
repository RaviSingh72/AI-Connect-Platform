import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

import { mobileApi } from "./api";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowAlert: true,
    shouldPlaySound: true,
    shouldSetBadge: true,
    shouldShowBanner: true,
    shouldShowList: true,
  }),
});

export async function registerAndroidPushNotifications(): Promise<string | null> {
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync("ai-connect-alerts", {
      name: "AI Connect Calls & WhatsApp",
      importance: Notifications.AndroidImportance.MAX,
      vibrationPattern: [0, 250, 250, 250],
      lightColor: "#4F46E5",
    });
  }

  const { status: existingStatus } = await Notifications.getPermissionsAsync();
  let finalStatus = existingStatus;
  if (existingStatus !== "granted") {
    const { status } = await Notifications.requestPermissionsAsync();
    finalStatus = status;
  }
  if (finalStatus !== "granted") {
    return null;
  }

  try {
    const tokenObj = await Notifications.getDevicePushTokenAsync();
    const token = String(tokenObj.data);
    await mobileApi.registerDeviceToken(token);
    return token;
  } catch {
    return null;
  }
}
