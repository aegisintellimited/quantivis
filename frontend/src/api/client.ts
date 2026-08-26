import axios from "axios";

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000",
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("aeg8_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export interface Organisation {
  id: string;
  name: string;
  industry: string | null;
  country: string | null;
  created_at: string;
}

export interface Membership {
  organisation: Organisation;
  role: "executive" | "ciso" | "risk_analyst" | "administrator";
}

export interface CurrentUser {
  user: {
    id: string;
    email: string;
    full_name: string | null;
    is_active: boolean;
    created_at: string;
  };
  memberships: Membership[];
}

export async function login(email: string, password: string): Promise<string> {
  const form = new URLSearchParams();
  form.set("username", email);
  form.set("password", password);
  const { data } = await apiClient.post("/api/auth/login", form, {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  });
  return data.access_token as string;
}

export async function register(payload: {
  email: string;
  password: string;
  full_name?: string;
  organisation_name: string;
}): Promise<string> {
  const { data } = await apiClient.post("/api/auth/register", payload);
  return data.access_token as string;
}

export async function fetchCurrentUser(): Promise<CurrentUser> {
  const { data } = await apiClient.get("/api/auth/me");
  return data as CurrentUser;
}
