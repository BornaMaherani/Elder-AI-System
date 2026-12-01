export type UserRole = "family" | "caregiver" | "center_manager";

export interface User {
  id: number;
  username: string;
  role: UserRole;
  full_name: string;
  phone?: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  role: UserRole;
  user: User;
}
