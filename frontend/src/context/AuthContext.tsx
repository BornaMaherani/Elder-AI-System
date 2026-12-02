import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { apiRequest, sessionExpiredEvent, write } from "../services/apiClient";
import type { TokenResponse, User, UserRole } from "../types/api";

interface RegisterInput {
  username: string;
  password: string;
  role: UserRole;
  manager_registration_code?: string;
  full_name: string;
  phone?: string;
}

interface AuthContextValue {
  user: User | null;
  restoring: boolean;
  restoredError: Error | null;
  notice: string;
  retry: () => void;
  login: (username: string, password: string) => Promise<User>;
  register: (data: RegisterInput) => Promise<User>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [restoring, setRestoring] = useState(() => Boolean(localStorage.getItem("access_token")));
  const [restoredError, setRestoredError] = useState<Error | null>(null);
  const [notice, setNotice] = useState("");
  const [attempt, setAttempt] = useState(0);

  const logout = useCallback(() => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("auth_user");
    setUser(null);
    setRestoring(false);
    setRestoredError(null);
    setNotice("");
  }, []);

  useEffect(() => {
    const expire = () => {
      logout();
      setNotice("نشست شما پایان یافته است. لطفاً دوباره وارد شوید.");
    };
    window.addEventListener(sessionExpiredEvent, expire);
    const syncSession = (event: StorageEvent) => {
      if (event.storageArea === localStorage && (event.key === "access_token" || event.key === null)) {
        window.location.reload();
      }
    };
    window.addEventListener("storage", syncSession);
    return () => {
      window.removeEventListener(sessionExpiredEvent, expire);
      window.removeEventListener("storage", syncSession);
    };
  }, [logout]);

  useEffect(() => {
    const token = localStorage.getItem("access_token");
    if (!token) return;
    const request = new AbortController();
    const isCurrent = () => !request.signal.aborted && localStorage.getItem("access_token") === token;
    apiRequest<User>("/auth/me", { signal: request.signal })
      .then((account) => { if (isCurrent()) setUser(account); })
      .catch((error: Error) => { if (isCurrent()) setRestoredError(error); })
      .finally(() => { if (isCurrent()) setRestoring(false); });
    return () => request.abort();
  }, [attempt]);

  function retry() {
    setRestoredError(null);
    setRestoring(true);
    setAttempt((value) => value + 1);
  }

  async function login(username: string, password: string) {
    const result = await write<TokenResponse>("/auth/login", "POST", { username, password });
    localStorage.setItem("access_token", result.access_token);
    localStorage.removeItem("auth_user");
    setUser(result.user);
    setNotice("");
    return result.user;
  }

  function register(data: RegisterInput) {
    return write<User>("/auth/register", "POST", data);
  }

  return <AuthContext.Provider value={{ user, restoring, restoredError, notice, retry, login, register, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const state = useContext(AuthContext);
  if (!state) throw new Error("AuthProvider is required");
  return state;
}
