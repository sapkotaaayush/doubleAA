// Auth state management as a React context.
//
// On mount we try to validate any stored JWT by calling /auth/me. If it's
// still valid the user is kept logged in; if it 401s we clear the stale
// token and show Login. This is the mechanism that makes refresh-persistent
// auth actually work.

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import * as api from "./api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  // Validate stored token on mount.
  useEffect(() => {
    const token = api.getToken();
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .fetchMe()
      .then((me) => setUser(me))
      .catch(() => {
        api.clearToken();
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const signIn = useCallback(async ({ email, password }) => {
    const { token, user: u } = await api.login({ email, password });
    api.setToken(token);
    setUser(u);
  }, []);

  const signUp = useCallback(async ({ email, password, displayName }) => {
    const { token, user: u } = await api.signup({
      email,
      password,
      display_name: displayName || null,
    });
    api.setToken(token);
    setUser(u);
  }, []);

  const signOut = useCallback(() => {
    api.clearToken();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, signIn, signUp, signOut }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
