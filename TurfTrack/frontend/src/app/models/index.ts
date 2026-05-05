export interface User {
  id: number;
  username: string;
  is_admin: boolean;
  created_at: string;
}

export interface Race {
  id: number;
  title: string;
  description: string | null;
  video_path: string;
  thumbnail_path: string | null;
  summary_path: string | null;
  is_stumped: boolean;
  is_hidden: boolean;
  like_count: number;
  created_at: string;
}

export interface Comment {
  id: number;
  race_id: number;
  user_id: number;
  username: string;
  text: string;
  timestamp: string;
}

export interface Token {
  access_token: string;
  token_type: string;
}
