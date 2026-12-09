export interface InviteCredentials {
  roomCode: string;
  password: string;
}

declare global {
  interface Window {
    Telegram?: {
      WebApp?: {
        initData?: string;
        initDataUnsafe?: {
          start_param?: string;
        };
        ready?: () => void;
        expand?: () => void;
        close?: () => void;
        setBackgroundColor?: (color: string) => void;
        setHeaderColor?: (color: string) => void;
        setBottomBarColor?: (color: string) => void;
      };
    };
  }
}

export function getTelegramInitData(): string {
  return window.Telegram?.WebApp?.initData || "";
}

export function closeWebApp(): void {
  window.Telegram?.WebApp?.close?.();
}

function decodeBase64Utf8(base64UrlText: string): string {
  let encoded = base64UrlText.replace(/-/g, "+").replace(/_/g, "/");
  while (encoded.length % 4 !== 0) {
    encoded += "=";
  }
  const binary = atob(encoded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new TextDecoder().decode(bytes);
}

export function parseStartParamCredentials(rawParam: string): InviteCredentials | null {
  const cleanParam = rawParam.trim();
  if (!cleanParam || !cleanParam.startsWith("g_")) {
    return null;
  }
  try {
    const decodedText = decodeBase64Utf8(cleanParam.slice(2));
    const parsed = JSON.parse(decodedText) as { r?: unknown; p?: unknown };
    if (typeof parsed.r === "string" && typeof parsed.p === "string") {
      const roomCode = parsed.r.trim().toUpperCase();
      if (roomCode && parsed.p.length > 0) {
        return {
          roomCode,
          password: parsed.p,
        };
      }
    }
  } catch {
    return null;
  }
  return null;
}

export function extractInviteCredentialsFromLocation(): InviteCredentials | null {
  const params = new URLSearchParams(window.location.search);
  const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));

  const startParam =
    window.Telegram?.WebApp?.initDataUnsafe?.start_param ||
    params.get("tgWebAppStartParam") ||
    params.get("startapp") ||
    hashParams.get("tgWebAppStartParam") ||
    hashParams.get("startapp") ||
    "";
  const fromStartParam = parseStartParamCredentials(startParam);

  const queryCode = (params.get("room") || hashParams.get("room") || "").trim().toUpperCase();
  const queryPwd = params.get("pwd") ?? hashParams.get("pwd") ?? "";

  const resolvedCode = fromStartParam?.roomCode || queryCode;
  const resolvedPwd = fromStartParam?.password || queryPwd;

  if (resolvedCode && resolvedPwd) {
    return { roomCode: resolvedCode, password: resolvedPwd };
  }
  return null;
}

export function applyDarkTheme(): void {
  const tgApp = window.Telegram?.WebApp;
  tgApp?.ready?.();
  tgApp?.expand?.();
  tgApp?.setBackgroundColor?.("#0b0a14");
  tgApp?.setHeaderColor?.("#0b0a14");
  tgApp?.setBottomBarColor?.("#0b0a14");
}
