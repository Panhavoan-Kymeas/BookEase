import { apiRequest } from "./client";
import type { LoginRequest, RegisterRequest, TokenResponse, User } from "./types";

export const authApi = {
  register: (data: RegisterRequest) =>
    apiRequest<User>("/auth/register", { method: "POST", body: data, auth: false }),
  login: (data: LoginRequest) =>
    apiRequest<TokenResponse>("/auth/login", { method: "POST", body: data, auth: false }),
  logout: () => apiRequest<void>("/auth/logout", { method: "POST", auth: false }),
};
