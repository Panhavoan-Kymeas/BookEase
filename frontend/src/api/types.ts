/** Friendly aliases over the generated OpenAPI types (src/api/schema.d.ts — do not edit that file). */
import type { components } from "./schema";

type Schemas = components["schemas"];

export type User = Schemas["UserRead"];
export type TokenResponse = Schemas["TokenResponse"];
export type RegisterRequest = Schemas["RegisterRequest"];
export type LoginRequest = Schemas["LoginRequest"];
export type UserUpdate = Schemas["UserUpdate"];
export type PasswordChange = Schemas["PasswordChange"];

export type Business = Schemas["BusinessRead"];
export type BusinessPublic = Schemas["BusinessPublic"];
export type BusinessCreate = Schemas["BusinessCreate"];
export type BusinessUpdate = Schemas["BusinessUpdate"];
export type MyBusiness = Schemas["MyBusiness"];
export type Member = Schemas["MemberRead"];
export type MemberRole = Schemas["MemberRole"];

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
