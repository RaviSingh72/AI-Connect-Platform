const fs = require("fs");
const path = require("path");

module.exports = ({ config }) => {
  const googleServicesPath = path.resolve(__dirname, "google-services.json");
  const envGoogleServices = process.env.GOOGLE_SERVICES_JSON;
  const resolvedGoogleServices = fs.existsSync(googleServicesPath)
    ? "./google-services.json"
    : envGoogleServices || undefined;

  return {
    ...config,
    android: {
      ...config.android,
      ...(resolvedGoogleServices ? { googleServicesFile: resolvedGoogleServices } : {}),
    },
    extra: {
      ...config.extra,
      apiUrl: process.env.EXPO_PUBLIC_API_URL || config.extra?.apiUrl,
    },
  };
};
