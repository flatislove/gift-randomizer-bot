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
  try {
    window.Telegram?.WebApp?.close?.();
  } catch {
    // Ignore client close errors outside Telegram WebApp
  }
}

function decodeBase64Utf8(base64UrlText: string): string {
  const normalized = base64UrlText.replace(/-/g, "+").replace(/_/g, "/").replace(/=+$/, "");
  const padLength = (4 - (normalized.length % 4)) % 4;
  const encoded = normalized + "=".repeat(padLength);
  const binary = atob(encoded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new TextDecoder().decode(bytes);
}

function safeDecodeUriComponent(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

export function parseStartParamCredentials(rawParam: string): InviteCredentials | null {
  const cleanParam = safeDecodeUriComponent(rawParam).trim();
  if (!cleanParam || !cleanParam.startsWith("g_")) {
    return null;
  }
  try {
    const decodedText = decodeBase64Utf8(cleanParam.slice(2));
    const parsed = JSON.parse(decodedText) as { r?: unknown; p?: unknown };
    if (typeof parsed.r === "string" && typeof parsed.p === "string") {
      const roomCode = parsed.r.trim().toUpperCase();
      const password = parsed.p.trim();
      if (roomCode && password.length > 0) {
        return {
          roomCode,
          password,
        };
      }
    }
  } catch {
    return null;
  }
  return null;
}

export function extractInviteCredentialsFromLocation(): InviteCredentials | null {
  if (typeof window === "undefined") {
    return null;
  }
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
  const queryPwd = (params.get("pwd") ?? hashParams.get("pwd") ?? "").trim();

  const resolvedCode = fromStartParam?.roomCode || queryCode;
  const resolvedPwd = fromStartParam?.password || queryPwd;

  if (resolvedCode && resolvedPwd) {
    return { roomCode: resolvedCode, password: resolvedPwd };
  }
  return null;
}

export function applyDarkTheme(): void {
  if (typeof window === "undefined") {
    return;
  }
  const tgApp = window.Telegram?.WebApp;
  if (!tgApp) {
    return;
  }
  try {
    tgApp.ready?.();
    tgApp.expand?.();
  } catch {
    // Ignore unsupported lifecycle calls
  }
  for (const apply of [
    () => tgApp.setBackgroundColor?.("#0b0a14"),
    () => tgApp.setHeaderColor?.("#0b0a14"),
    () => tgApp.setBottomBarColor?.("#0b0a14"),
  ]) {
    try {
      apply();
    } catch {
      // Older Telegram clients reject unsupported color methods
    }
  }
}
