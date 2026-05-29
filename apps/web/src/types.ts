// Доменные типы. Дублируют API-схемы (raw OpenAPI-генерация — `pnpm gen:api`).

export type UUID = string;
export type ISODate = string;

export type BoardRole = "OWNER" | "EDITOR" | "VIEWER";

export interface UserDTO {
  id: UUID;
  email: string;
  display_name: string;
  created_at: ISODate;
}

export interface TokenPair {
  access_token: string;
  access_expires_at: ISODate;
  refresh_token: string;
  refresh_expires_at: ISODate;
  token_type: string;
}

export interface AuthResponse {
  user: UserDTO;
  tokens: TokenPair;
}

export interface BoardDTO {
  id: UUID;
  title: string;
  owner_id: UUID;
  role: BoardRole;
  created_at: ISODate;
  updated_at: ISODate;
}

export interface MemberDTO {
  user_id: UUID;
  email: string;
  display_name: string;
  role: BoardRole;
  joined_at: ISODate;
}

export interface InviteDTO {
  id: UUID;
  board_id: UUID;
  role: BoardRole;
  email: string | null;
  token: string;
  invite_url: string;
  expires_at: ISODate;
}

export interface ApiError {
  error: {
    code: string;
    message: string;
    details: Record<string, unknown>;
  };
}
