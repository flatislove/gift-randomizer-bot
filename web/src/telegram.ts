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

export function parseStartParamCredentials(rawParam: string): InviteCredentials | null {
  if (!rawParam) {
    return null;
  }
  if (rawParam.startsWith("g_")) {
    try {
      let encoded = rawParam.slice(2).replace(/-/g, "+").replace(/_/g, "/");
      while (encoded.length % 4 !== 0) {
        encoded += "=";
      }
      const decodedText = atob(encoded);
      const parsed = JSON.parse(decodedText) as { r?: string; p?: string };
      if (parsed.r && parsed.p) {
        return {
          roomCode: String(parsed.r).trim().toUpperCase(),
          password: String(parsed.p),
        };
      }
    } catch {
      return null;
    }
  }
  return null;
}

export function extractInviteCredentialsFromLocation(): InviteCredentials | null {
  const params = new URLSearchParams(window.location.search);
  const startParam =
    window.Telegram?.WebApp?.initDataUnsafe?.start_param ||
    params.get("tgWebAppStartParam") ||
    "";
  const fromStartParam = parseStartParamCredentials(startParam);

  const queryCode = (params.get("room") || "").trim().toUpperCase();
  const queryPwd = params.get("pwd") || "";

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
