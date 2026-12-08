import { useMutation } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { User } from "@/types/api";

type SignupPayload = { email: string; password: string; full_name?: string };

export function useSignup() {
  return useMutation({
    mutationFn: (payload: SignupPayload) => api.post<User>("/auth/signup", payload),
  });
}
