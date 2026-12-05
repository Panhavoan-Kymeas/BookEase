/**
 * Demo logins created by backend/scripts/seed_demo.py (keep the two lists in sync). Shown in
 * development, or in a deployed demo built with VITE_DEMO_LOGINS=true; never otherwise.
 */
export const DEMO_PASSWORD = "demo-password-123";
export const DEMO_ACCOUNTS = [
  { email: "customer@demo.example.com", role: "Customer" },
  { email: "owner@demo.example.com", role: "Owner · Riverside Hair Studio" },
  { email: "admin@demo.example.com", role: "Admin · Riverside Hair Studio" },
  { email: "anna@demo.example.com", role: "Staff · Riverside Hair Studio" },
  { email: "clinic@demo.example.com", role: "Owner · Lotus Wellness Clinic" },
];

export const showDemoAccounts = import.meta.env.DEV || import.meta.env.VITE_DEMO_LOGINS === "true";
