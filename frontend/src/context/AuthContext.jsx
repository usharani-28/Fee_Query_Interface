import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import api, { TOKEN_KEY, USER_KEY, unwrap } from "../services/api";

const AuthContext = createContext(null);

function readUser() {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY));
  const [user, setUser] = useState(readUser);
  const [initializing, setInitializing] = useState(Boolean(localStorage.getItem(TOKEN_KEY)));

  const clearSession = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    setToken(null);
    setUser(null);
  }, []);

  // Verify a stored token against the backend once on load.
  useEffect(() => {
    let active = true;
    const stored = localStorage.getItem(TOKEN_KEY);
    if (!stored) {
      setInitializing(false);
      return undefined;
    }
    api
      .get("/api/auth/me")
      .then((res) => {
        if (!active) return;
        const payload = unwrap(res);
        if (payload?.user) {
          setUser(payload.user);
          localStorage.setItem(USER_KEY, JSON.stringify(payload.user));
        }
      })
      .catch(() => {
        if (active) clearSession();
      })
      .finally(() => {
        if (active) setInitializing(false);
      });
    return () => {
      active = false;
    };
  }, [clearSession]);

  useEffect(() => {
    const onUnauthorized = () => {
      setToken(null);
      setUser(null);
    };
    window.addEventListener("fqa:unauthorized", onUnauthorized);
    return () => window.removeEventListener("fqa:unauthorized", onUnauthorized);
  }, []);

  const login = useCallback(async (path, credentials) => {
    const res = await api.post(path, credentials);
    const data = unwrap(res);
    localStorage.setItem(TOKEN_KEY, data.token);
    localStorage.setItem(USER_KEY, JSON.stringify(data.user));
    setToken(data.token);
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      if (localStorage.getItem(TOKEN_KEY)) await api.post("/api/auth/logout");
    } catch {
      // Even if the server call fails, clear the local session.
    }
    clearSession();
  }, [clearSession]);

  const setSessionToken = useCallback((newToken) => {
    if (newToken) {
      localStorage.setItem(TOKEN_KEY, newToken);
      setToken(newToken);
    }
  }, []);

  const updateUser = useCallback((newUser) => {
    if (newUser) {
      localStorage.setItem(USER_KEY, JSON.stringify(newUser));
      setUser(newUser);
    }
  }, []);

  const value = useMemo(
    () => ({ token, user, initializing, login, logout, updateUser, setSessionToken, clearSession }),
    [token, user, initializing, login, logout, updateUser, setSessionToken, clearSession]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export const ROLE_HOME = {
  student: "/student/dashboard",
  parent: "/parent/dashboard",
  admin: "/admin/dashboard",
};

export const ROLE_LOGIN = {
  student: "/student/login",
  parent: "/parent/login",
  admin: "/admin/login",
};
