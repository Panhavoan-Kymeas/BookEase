import { apiRequest } from "./client";
import type { MyBusiness, PasswordChange, User, UserUpdate } from "./types";

export const usersApi = {
  me: () => apiRequest<User>("/users/me"),
  updateMe: (data: UserUpdate) => apiRequest<User>("/users/me", { method: "PATCH", body: data }),
  changePassword: (data: PasswordChange) =>
    apiRequest<void>("/users/me/password", { method: "POST", body: data }),
  myBusinesses: () => apiRequest<MyBusiness[]>("/users/me/businesses"),
};
