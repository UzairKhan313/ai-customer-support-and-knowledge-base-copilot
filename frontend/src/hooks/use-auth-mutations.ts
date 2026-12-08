import { useMutation } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { TokenResponse, User } from "@/types/api";

type SignupPayload = { email: string; password: string; full_name?: string };
type LoginPayload = { email: string; password: string };

export function useSignup() {
  return useMutation({
    mutationFn: (payload: SignupPayload) => api.post<User>("/auth/signup", payload),
  });
}

export function useLogin() {
  return useMutation({
    mutationFn: (payload: LoginPayload) => api.post<TokenResponse>("/auth/login", payload),
  });
}
