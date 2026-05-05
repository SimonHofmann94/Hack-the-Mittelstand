import { Component, Input, Output, EventEmitter, inject } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Race } from '../../models';
import { RaceService } from '../../services/race.service';

@Component({
  selector: 'app-admin-race-card',
  standalone: true,
  imports: [DatePipe, FormsModule],
  template: `
    <div class="card-dark p-4 flex items-center justify-between gap-4 {{ race.is_hidden ? 'opacity-50' : '' }}">
      <div class="flex items-center gap-4 flex-1 min-w-0">
        <div class="w-20 h-12 bg-gray-800 rounded-lg overflow-hidden flex-shrink-0">
          @if (race.thumbnail_path) {
            <img
              [src]="'http://localhost:8000' + race.thumbnail_path.replace('./', '/')"
              [alt]="race.title"
              class="w-full h-full object-cover"
            />
          } @else {
            <div class="w-full h-full flex items-center justify-center bg-emerald-900">
              <i class="pi pi-video text-emerald-700"></i>
            </div>
          }
        </div>

        <div class="min-w-0">
          <h4 class="font-semibold text-white truncate">{{ race.title }}</h4>
          @if (race.description) {
            <p class="text-sm text-gray-400 truncate">{{ race.description }}</p>
          }
          <div class="flex items-center gap-2 text-sm text-gray-400">
            <span>{{ race.created_at | date: 'mediumDate' }}</span>
            @if (race.is_stumped) {
              <span class="text-gold-500"><i class="pi pi-star-fill text-xs"></i> Analyzed</span>
            }
            @if (race.is_hidden) {
              <span class="text-red-400"><i class="pi pi-eye-slash text-xs"></i> Hidden</span>
            }
          </div>
        </div>
      </div>

      <div class="flex items-center gap-2 flex-shrink-0">
        @if (!race.is_hidden) {
          <button
            (click)="showEdit = true"
            class="bg-emerald-700/30 hover:bg-emerald-700/50 text-emerald-400 w-8 h-8 rounded-lg transition-all flex items-center justify-center"
          >
            <i class="pi pi-plus text-sm"></i>
          </button>

          <button
            [class]="race.is_stumped ? 'bg-gold-500/20 text-gold-500' : 'btn-gold'"
            [disabled]="race.is_stumped"
            (click)="analyze.emit(race.id)"
            class="text-sm font-medium py-1.5 px-3 rounded-lg transition-all duration-200 disabled:cursor-not-allowed"
          >
            @if (race.is_stumped) {
              <i class="pi pi-check mr-1"></i> Analyzed
            } @else {
              <i class="pi pi-video mr-1"></i> Analyze Video
            }
          </button>

          <button
            (click)="hide.emit(race.id)"
            class="btn-danger text-sm font-medium py-1.5 px-3 rounded-lg"
          >
            <i class="pi pi-eye-slash mr-1"></i> Hide
          </button>
        }
      </div>
    </div>

    @if (showEdit) {
      <div class="card-dark p-4 border-t-2 border-emerald-600 mt-1">
        <h4 class="text-sm font-semibold text-emerald-400 mb-3"><i class="pi pi-pencil mr-1"></i> Edit Race Data</h4>
        <div class="flex flex-col sm:flex-row gap-3">
          <input
            type="text"
            [(ngModel)]="editTitle"
            placeholder="Race title"
            class="input-dark flex-1 text-sm"
          />
          <input
            type="text"
            [(ngModel)]="editDescription"
            placeholder="Description (optional)"
            class="input-dark flex-1 text-sm"
          />
          <div class="flex gap-2">
            <button (click)="save()" [disabled]="saving" class="btn-primary text-sm whitespace-nowrap">
              @if (saving) {
                <i class="pi pi-spin pi-spinner mr-1"></i> Saving...
              } @else {
                <i class="pi pi-check mr-1"></i> Save
              }
            </button>
            <button (click)="showEdit = false" class="text-gray-400 hover:text-white px-3 py-1.5 text-sm">
              <i class="pi pi-times mr-1"></i> Cancel
            </button>
          </div>
        </div>
      </div>
    }
  `
})
export class AdminRaceCardComponent {
  raceService = inject(RaceService);
  @Input({ required: true }) race!: Race;
  @Output() analyze = new EventEmitter<number>();
  @Output() hide = new EventEmitter<number>();

  showEdit = false;
  editTitle = '';
  editDescription = '';
  saving = false;

  ngOnChanges() {
    this.editTitle = this.race.title;
    this.editDescription = this.race.description || '';
  }

  async save() {
    this.saving = true;
    try {
      await this.raceService.updateRace(this.race.id, {
        title: this.editTitle,
        description: this.editDescription || undefined,
      });
      await this.raceService.loadAdminRaces();
      this.showEdit = false;
    } finally {
      this.saving = false;
    }
  }
}
