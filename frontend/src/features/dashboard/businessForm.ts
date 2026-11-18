import { z } from "zod";

const optionalText = (max: number) => z.string().trim().max(max);

/** Profile fields shared by the create and settings forms (empty string = not set). */
export const profileSchema = z.object({
  name: z.string().trim().min(1, "Enter a name").max(200),
  description: optionalText(5000),
  timezone: z.string().min(1, "Choose a timezone"),
  currency: z.string().regex(/^[A-Z]{3}$/, "Use a 3-letter ISO code, e.g. USD"),
  address_line1: optionalText(200),
  address_line2: optionalText(200),
  city: optionalText(100),
  region: optionalText(100),
  postal_code: optionalText(20),
  country: z
    .string()
    .trim()
    .regex(/^([A-Za-z]{2})?$/, "Use a 2-letter country code"),
  phone: optionalText(32),
  email: z.union([z.literal(""), z.email("Enter a valid email")]),
  website: z.union([z.literal(""), z.url("Enter a full URL, e.g. https://example.com")]),
});

export type ProfileValues = z.infer<typeof profileSchema>;

export const PROFILE_FIELDS = Object.keys(profileSchema.shape);
