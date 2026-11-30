/** Shared API types (wire format uses snake_case, mapped to camelCase below). */

export type UserRole = "user" | "admin";

export interface ApiUserDto {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  version: number;
}

export interface AuthTokensDto {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: ApiUserDto;
}

/** camelCase application-side user model. */
export interface AuthUser {
  id: string;
  email: string;
  fullName: string;
  role: UserRole;
  isActive: boolean;
  createdAt: string;
  version: number;
}

export interface AuthTokens {
  accessToken: string;
  refreshToken: string;
  expiresInSeconds: number;
}

export function toAuthUser(dto: ApiUserDto): AuthUser {
  return {
    id: dto.id,
    email: dto.email,
    fullName: dto.full_name,
    role: dto.role,
    isActive: dto.is_active,
    createdAt: dto.created_at,
    version: dto.version,
  };
}

export function toAuthTokens(dto: AuthTokensDto): AuthTokens {
  return {
    accessToken: dto.access_token,
    refreshToken: dto.refresh_token,
    expiresInSeconds: dto.expires_in,
  };
}
