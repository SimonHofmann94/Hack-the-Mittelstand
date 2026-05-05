import { Component, Input, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DatePipe } from '@angular/common';
import { Race } from '../../models';
import { RaceService } from '../../services/race.service';

@Component({
  selector: 'app-race-card',
  standalone: true,
  imports: [RouterLink, DatePipe],
  template: `
    <div class="card-dark overflow-hidden group hover:border-gold-500/50 transition-all duration-300">
      <div class="relative aspect-video bg-gray-800 overflow-hidden">
        @if (race.thumbnail_path) {
          <img
            [src]="'http://localhost:8000' + race.thumbnail_path.replace('./', '/')"
            [alt]="race.title"
            class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
          />
        } @else {
          <div class="w-full h-full flex items-center justify-center bg-gradient-to-br from-emerald-900 to-gray-900">
            <i class="pi pi-video text-5xl text-emerald-700"></i>
          </div>
        }

        @if (race.is_stumped) {
          <div class="absolute top-3 right-3 bg-gold-500 text-gray-900 text-xs font-bold px-3 py-1 rounded-full shadow-lg">
            <i class="pi pi-star-fill mr-1"></i> Highlight
          </div>
        }

        <div class="absolute inset-0 bg-black/0 group-hover:bg-black/40 transition-all duration-300 flex items-center justify-center">
          <i class="pi pi-play-circle text-6xl text-white opacity-0 group-hover:opacity-100 transition-opacity duration-300 drop-shadow-lg"></i>
        </div>
      </div>

      <div class="p-4">
        <div class="flex items-center justify-between mb-2">
          <h3 class="text-lg font-semibold text-white truncate flex-1">{{ race.title }}</h3>
          <button
            (click)="handleLike()"
            class="flex items-center gap-1 text-sm px-2 py-1 rounded-lg transition-all hover:bg-emerald-700/30 ml-2"
            [class.text-emerald-400]="race.like_count > 0"
            [class.text-gray-400]="race.like_count === 0"
          >
            <i class="pi pi-heart-fill"></i>
            <span>{{ race.like_count }}</span>
          </button>
        </div>

        @if (race.description) {
          <p class="text-gray-500 text-sm truncate mb-2">{{ race.description }}</p>
        }

        <p class="text-gray-400 text-sm">{{ race.created_at | date: 'mediumDate' }}</p>
        <a
          [routerLink]="['/race', race.id]"
          class="block mt-3 text-center bg-emerald-700/80 hover:bg-emerald-600 text-white font-medium py-2 rounded-lg transition-colors"
        >
          <i class="pi pi-play mr-1"></i> Watch Race
        </a>
      </div>
    </div>
  `
})
export class RaceCardComponent {
  @Input({ required: true }) race!: Race;
  raceService = inject(RaceService);

  async handleLike() {
    await this.raceService.likeRace(this.race.id);
    await this.raceService.loadRaces();
  }
}
