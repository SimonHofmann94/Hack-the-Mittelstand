import { Component, inject, OnInit } from '@angular/core';
import { Router } from '@angular/router';
import { RaceCardComponent } from '../race-card/race-card.component';
import { RaceService } from '../../services/race.service';
import { AuthService } from '../../services/auth.service';

@Component({
  selector: 'app-user-dashboard',
  standalone: true,
  imports: [RaceCardComponent],
  template: `
    <div class="min-h-screen bg-gray-950">
      <nav class="bg-gray-900/80 backdrop-blur border-b border-gray-800 sticky top-0 z-50">
        <div class="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <h1 class="text-2xl font-bold text-gold-500">
            <i class="pi pi-trophy mr-2"></i>WETT STAR
          </h1>
          <div class="flex items-center gap-4">
            <span class="text-gray-300">
              <i class="pi pi-user mr-1"></i> {{ authService.currentUser()?.username }}
            </span>
            @if (authService.isAdmin()) {
              <a routerLink="/admin" class="btn-gold text-sm">
                <i class="pi pi-cog mr-1"></i> Admin
              </a>
            }
            <button (click)="logout()" class="text-gray-400 hover:text-white transition-colors">
              <i class="pi pi-sign-out text-xl"></i>
            </button>
          </div>
        </div>
      </nav>

      <div class="horse-race-banner">
        <div class="ground-line"></div>
        <div class="dirt"></div>
        <div class="horse horse-1">
          <div class="horse-body-group">
            <div class="horse-tail"></div>
            <div class="horse-torso"></div>
            <div class="horse-chest"></div>
            <div class="horse-neck"></div>
            <div class="horse-head"></div>
            <div class="horse-ear"></div>
            <div class="horse-mane"></div>
            <div class="horse-leg leg-fl"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-fr"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-bl"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-br"><div class="knee"></div><div class="hoof"></div></div>
          </div>
        </div>
        <div class="horse horse-2">
          <div class="horse-body-group">
            <div class="horse-tail"></div>
            <div class="horse-torso"></div>
            <div class="horse-chest"></div>
            <div class="horse-neck"></div>
            <div class="horse-head"></div>
            <div class="horse-ear"></div>
            <div class="horse-mane"></div>
            <div class="horse-leg leg-fl"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-fr"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-bl"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-br"><div class="knee"></div><div class="hoof"></div></div>
          </div>
        </div>
        <div class="horse horse-3">
          <div class="horse-body-group">
            <div class="horse-tail"></div>
            <div class="horse-torso"></div>
            <div class="horse-chest"></div>
            <div class="horse-neck"></div>
            <div class="horse-head"></div>
            <div class="horse-ear"></div>
            <div class="horse-mane"></div>
            <div class="horse-leg leg-fl"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-fr"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-bl"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-br"><div class="knee"></div><div class="hoof"></div></div>
          </div>
        </div>
        <div class="horse horse-4">
          <div class="horse-body-group">
            <div class="horse-tail"></div>
            <div class="horse-torso"></div>
            <div class="horse-chest"></div>
            <div class="horse-neck"></div>
            <div class="horse-head"></div>
            <div class="horse-ear"></div>
            <div class="horse-mane"></div>
            <div class="horse-leg leg-fl"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-fr"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-bl"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-br"><div class="knee"></div><div class="hoof"></div></div>
          </div>
        </div>
        <div class="horse horse-5">
          <div class="horse-body-group">
            <div class="horse-tail"></div>
            <div class="horse-torso"></div>
            <div class="horse-chest"></div>
            <div class="horse-neck"></div>
            <div class="horse-head"></div>
            <div class="horse-ear"></div>
            <div class="horse-mane"></div>
            <div class="horse-leg leg-fl"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-fr"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-bl"><div class="knee"></div><div class="hoof"></div></div>
            <div class="horse-leg leg-br"><div class="knee"></div><div class="hoof"></div></div>
          </div>
        </div>
      </div>

      <main class="max-w-7xl mx-auto px-6 py-8">
        <div class="mb-8">
          <h2 class="text-3xl font-bold text-white">
            <i class="pi pi-flag mr-2 text-emerald-500"></i>Live Feed
          </h2>
          <p class="text-gray-400 mt-1">Browse the latest race highlights</p>
        </div>

        @if (raceService.races().length === 0) {
          <div class="text-center py-16">
            <i class="pi pi-video text-6xl text-gray-700 mb-4"></i>
            <p class="text-gray-400">No races available yet. Check back soon!</p>
          </div>
        } @else {
          <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            @for (race of raceService.races(); track race.id) {
              <app-race-card [race]="race" />
            }
          </div>
        }
      </main>
    </div>
  `
})
export class UserDashboardComponent implements OnInit {
  raceService = inject(RaceService);
  authService = inject(AuthService);
  router = inject(Router);

  async ngOnInit() {
    await this.raceService.loadRaces();
  }

  logout() {
    this.authService.logout();
    this.router.navigate(['/login']);
  }
}
