# AI Connect Mobile (Android-First React Native / Expo)

## 1. Local Development

```powershell
cd mobile
npm install
Copy-Item .env.example .env
# Edit .env and set EXPO_PUBLIC_API_URL (use http://10.0.2.2:8000/api/v1 for local Android emulator)
npm run android
```

## 2. Production Railway & Firebase FCM Setup

1. Replace `https://YOUR-RAILWAY-BACKEND.up.railway.app/api/v1` in `eas.json` (or set `EXPO_PUBLIC_API_URL` via `eas secret:create`) with your real Railway HTTPS URL. WebSocket URLs (`wss://...`) are derived automatically.
2. For Android Push Notifications (FCM): download `google-services.json` from Firebase Console (package name `com.aiconnect.app`) and place it at `mobile/google-services.json` (or upload via EAS file secret `GOOGLE_SERVICES_JSON`). `app.config.js` attaches it automatically when present.

## 3. Verification & EAS Cloud Build (Android APK)

```powershell
cd mobile
npm run typecheck
npm install -g eas-cli
eas login
eas init
eas build -p android --profile preview
```

For Google Play Store `.aab`:
```powershell
eas build -p android --profile production
```
