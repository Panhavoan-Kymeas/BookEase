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

export type Employee = Schemas["EmployeeRead"];
export type EmployeeCreate = Schemas["EmployeeCreate"];
export type EmployeeUpdate = Schemas["EmployeeUpdate"];
export type EmployeePublic = Schemas["EmployeePublic"];
export type Service = Schemas["ServiceRead"];
export type ServiceCreate = Schemas["ServiceCreate"];
export type ServiceUpdate = Schemas["ServiceUpdate"];
export type ServicePublic = Schemas["ServicePublic"];
export type WeeklyInterval = Schemas["WeeklyInterval"];
export type AvailabilityException = Schemas["ExceptionRead"];
export type ExceptionCreate = Schemas["ExceptionCreate"];
export type ExceptionKind = Schemas["ExceptionKind"];
export type Invitation = Schemas["InvitationRead"];
export type InvitationCreated = Schemas["InvitationCreated"];

export type Availability = Schemas["AvailabilityRead"];
export type Slot = Schemas["SlotRead"];
export type Appointment = Schemas["AppointmentRead"];
export type AppointmentCreate = Schemas["AppointmentCreate"];
export type AppointmentStatus = Schemas["AppointmentStatus"];
export type AppointmentEvent = Schemas["EventRead"];
export type Customer = Schemas["CustomerRead"];
export type StaffAppointmentCreate = Schemas["StaffAppointmentCreate"];
export type CustomerCreate = Schemas["CustomerCreate"];

export type Payment = Schemas["PaymentRead"];
export type PaymentStatus = Schemas["PaymentStatus"];
export type SummaryReport = Schemas["SummaryReport"];
export type RevenueReport = Schemas["RevenueReport"];
