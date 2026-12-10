import { z } from "zod";

// Same rules as the backend (OrganizationName / InvitationCreate)
export const orgNameSchema = z.object({
  name: z.string().trim().min(1, "Name is required").max(255, "Name is too long"),
});

export const inviteSchema = z.object({
  email: z.email("Enter a valid email address"),
  role: z.enum(["admin", "member"]),
});

export type OrgNameValues = z.infer<typeof orgNameSchema>;
export type InviteValues = z.infer<typeof inviteSchema>;
