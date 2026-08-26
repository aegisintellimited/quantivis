import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, ReactNode, useContext, useState } from "react";

import { CurrentUser, fetchCurrentUser } from "../api/client";

interface AuthContextValue {
  token: string | null;
  currentUser: CurrentUser | undefined;
  isLoading: boolean;
  setToken: (token: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string | null>(
    () => localStorage.getItem("aeg8_token")
  );
  const queryClient = useQueryClient();

  const { data: currentUser, isLoading } = useQuery({
    queryKey: ["currentUser", token],
    queryFn: fetchCurrentUser,
    enabled: Boolean(token),
    retry: false,
  });

  function setToken(newToken: string) {
    localStorage.setItem("aeg8_token", newToken);
    setTokenState(newToken);
  }

  function logout() {
    localStorage.removeItem("aeg8_token");
    setTokenState(null);
    queryClient.clear();
  }

  return (
    <AuthContext.Provider value={{ token, currentUser, isLoading, setToken, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within an AuthProvider");
  return ctx;
}
