import { Injectable, signal, computed } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { User, Token } from '../models';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private apiUrl = 'http://localhost:8000/api/auth';
  private tokenKey = 'turftack_token';

  currentUser = signal<User | null>(null);
  isAuthenticated = computed(() => !!this.currentUser());
  isAdmin = computed(() => this.currentUser()?.is_admin ?? false);

  constructor(private http: HttpClient) {
    this.loadUser();
  }

  private loadUser() {
    const token = localStorage.getItem(this.tokenKey);
    if (token) {
      firstValueFrom(this.http.get<User>(`${this.apiUrl}/me`))
        .then(user => this.currentUser.set(user))
        .catch(() => this.logout());
    }
  }

  async login(username: string, password: string): Promise<void> {
    const formData = new URLSearchParams();
    formData.set('username', username);
    formData.set('password', password);

    const token = await firstValueFrom(
      this.http.post<Token>(`${this.apiUrl}/login`, formData.toString(), {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      })
    );
    localStorage.setItem(this.tokenKey, token.access_token);
    this.currentUser.set(await firstValueFrom(this.http.get<User>(`${this.apiUrl}/me`)));
  }

  async register(username: string, password: string): Promise<void> {
    await firstValueFrom(
      this.http.post<User>(`${this.apiUrl}/register`, { username, password })
    );
    await this.login(username, password);
  }

  logout() {
    localStorage.removeItem(this.tokenKey);
    this.currentUser.set(null);
  }

  getToken(): string | null {
    return localStorage.getItem(this.tokenKey);
  }
}
