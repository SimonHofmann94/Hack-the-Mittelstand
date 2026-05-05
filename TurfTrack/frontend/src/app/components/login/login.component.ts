import { Component } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../../services/auth.service';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [FormsModule, RouterLink],
  template: `
    <div class="min-h-screen flex items-center justify-center bg-gray-950">
      <div class="card-dark p-8 w-full max-w-md">
        <div class="text-center mb-8">
          <h1 class="text-3xl font-bold text-gold-500">WETT STAR</h1>
          <p class="text-gray-400 mt-2">Sign in to continue</p>
        </div>

        <form (ngSubmit)="onSubmit()" class="space-y-4">
          <div>
            <label class="block text-sm font-medium text-gray-300 mb-1">Username</label>
            <input
              type="text"
              [(ngModel)]="username"
              name="username"
              required
              class="input-dark w-full"
              placeholder="Enter username"
            />
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-300 mb-1">Password</label>
            <input
              type="password"
              [(ngModel)]="password"
              name="password"
              required
              class="input-dark w-full"
              placeholder="Enter password"
            />
          </div>

          @if (error) {
            <p class="text-red-400 text-sm">{{ error }}</p>
          }

          <button type="submit" class="btn-primary w-full">Sign In</button>
        </form>

        <p class="text-center text-gray-400 mt-6">
          Don't have an account?
          <a routerLink="/register" class="text-gold-500 hover:text-gold-400">Register</a>
        </p>
      </div>
    </div>
  `
})
export class LoginComponent {
  username = '';
  password = '';
  error = '';

  constructor(
    private authService: AuthService,
    private router: Router
  ) {}

  async onSubmit() {
    this.error = '';
    try {
      await this.authService.login(this.username, this.password);
      this.router.navigate([this.authService.isAdmin() ? '/admin' : '/']);
    } catch (e: any) {
      this.error = e?.error?.detail || 'Invalid credentials';
    }
  }
}
