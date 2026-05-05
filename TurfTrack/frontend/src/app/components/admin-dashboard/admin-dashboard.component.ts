import { Component, inject, OnInit } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { AdminRaceCardComponent } from '../admin-race-card/admin-race-card.component';
import { RaceService } from '../../services/race.service';
import { AuthService } from '../../services/auth.service';

@Component({
  selector: 'app-admin-dashboard',
  standalone: true,
  imports: [FormsModule, RouterLink, AdminRaceCardComponent],
  template: `
    <div class="min-h-screen bg-gray-950">
      <nav class="bg-gray-900/80 backdrop-blur border-b border-gold-500/30 sticky top-0 z-50">
        <div class="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <h1 class="text-2xl font-bold text-gold-500">
            <i class="pi pi-trophy mr-2"></i>WETT STAR <span class="text-sm text-gold-400/70">Control Center</span>
          </h1>
          <div class="flex items-center gap-4">
            <button (click)="goToUserView()" class="btn-primary text-sm">
              <i class="pi pi-eye mr-1"></i> User View
            </button>
            <span class="text-gray-300">
              <i class="pi pi-user mr-1"></i> {{ authService.currentUser()?.username }}
            </span>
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
        <section class="mb-10">
          <h2 class="text-2xl font-bold text-white mb-4">
            <i class="pi pi-cloud-upload mr-2 text-emerald-500"></i>Upload New Race
          </h2>
          <div class="card-dark p-6">
            <form (ngSubmit)="onUpload()" class="space-y-4">
              <div>
                <label class="block text-sm font-medium text-gray-300 mb-1">Race Title</label>
                <input
                  type="text"
                  [(ngModel)]="title"
                  name="title"
                  required
                  class="input-dark w-full max-w-md"
                  placeholder="e.g., Grand Prix - Round 3"
                />
              </div>

              <div>
                <label class="block text-sm font-medium text-gray-300 mb-1">Video File (.mp4)</label>
                <div class="flex items-center gap-4">
                  <label class="btn-primary cursor-pointer">
                    <i class="pi pi-upload mr-1"></i> Choose File
                    <input
                      type="file"
                      (change)="onFileSelected($event)"
                      accept=".mp4"
                      class="hidden"
                    />
                  </label>
                  @if (selectedFile) {
                    <span class="text-gray-300">{{ selectedFile.name }}</span>
                  }
                </div>
              </div>

              @if (uploadError) {
                <p class="text-red-400 text-sm">{{ uploadError }}</p>
              }

              <button type="submit" [disabled]="!title || !selectedFile || uploading" class="btn-gold">
                @if (uploading) {
                  <i class="pi pi-spin pi-spinner mr-1"></i> Uploading...
                } @else {
                  <i class="pi pi-cloud-upload mr-1"></i> Upload Race
                }
              </button>
            </form>
          </div>
        </section>

        <section>
          <div class="flex items-center justify-between mb-4">
            <h2 class="text-2xl font-bold text-white">
              <i class="pi pi-list mr-2 text-emerald-500"></i>All Races
            </h2>
            <button (click)="refresh()" class="text-gray-400 hover:text-white transition-colors">
              <i class="pi pi-refresh text-xl"></i>
            </button>
          </div>

          @if (raceService.races().length === 0) {
            <div class="card-dark p-8 text-center">
              <p class="text-gray-400">No races uploaded yet.</p>
            </div>
          } @else {
            <div class="space-y-3">
              @for (race of raceService.races(); track race.id) {
                <app-admin-race-card
                  [race]="race"
                  (analyze)="handleAnalyze($event)"
                  (hide)="handleHide($event)"
                />
              }
            </div>
          }
        </section>
      </main>
    </div>
  `
})
export class AdminDashboardComponent implements OnInit {
  raceService = inject(RaceService);
  authService = inject(AuthService);
  router = inject(Router);

  title = '';
  selectedFile: File | null = null;
  uploading = false;
  uploadError = '';

  async ngOnInit() {
    await this.raceService.loadAdminRaces();
  }

  goToUserView() {
    this.router.navigate(['/']);
  }

  onFileSelected(event: Event) {
    const file = (event.target as HTMLInputElement).files?.[0];
    if (file) {
      this.selectedFile = file;
    }
  }

  async onUpload() {
    if (!this.title || !this.selectedFile) return;
    this.uploading = true;
    this.uploadError = '';
    try {
      await this.raceService.uploadRace(this.title, this.selectedFile);
      this.title = '';
      this.selectedFile = null;
      await this.raceService.loadAdminRaces();
    } catch (e: any) {
      this.uploadError = e?.error?.detail || 'Upload failed';
    } finally {
      this.uploading = false;
    }
  }

  async handleAnalyze(raceId: number) {
    await this.raceService.callStump(raceId);
    await this.raceService.loadAdminRaces();
  }

  async handleHide(raceId: number) {
    await this.raceService.hideRace(raceId);
    await this.raceService.loadAdminRaces();
  }

  async refresh() {
    await this.raceService.loadAdminRaces();
  }

  logout() {
    this.authService.logout();
    this.router.navigate(['/login']);
  }
}
