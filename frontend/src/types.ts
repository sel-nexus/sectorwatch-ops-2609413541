/** Public operator identity returned by the API. */
export interface Identity {
  id: string;
  email: string;
  name: string;
  role: string;
}

/** Authentication response shared by login and the session shell. */
export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: Identity;
}
