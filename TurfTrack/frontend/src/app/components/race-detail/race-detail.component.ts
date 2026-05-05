import { Component, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { DatePipe } from '@angular/common';
import { Race, Comment } from '../../models';
import { RaceService } from '../../services/race.service';
import { CommentService } from '../../services/comment.service';
import { AuthService } from '../../services/auth.service';

@Component({
  selector: 'app-race-detail',
  standalone: true,
  imports: [FormsModule, RouterLink, DatePipe],
  template: `
    <div class="min-h-screen bg-gray-950">
      <nav class="bg-gray-900/80 backdrop-blur border-b border-gray-800 sticky top-0 z-50">
        <div class="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <a routerLink="/" class="text-gold-500 hover:text-gold-400 transition-colors">
            <i class="pi pi-arrow-left mr-1"></i> Back to Feed
          </a>
          <div class="flex items-center gap-4">
            @if (authService.isAdmin()) {
              <button (click)="goToAdmin()" class="btn-gold text-sm">
                <i class="pi pi-cog mr-1"></i> Admin
              </button>
            }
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
        @for (n of [1,2,3,4,5]; track n) {
          <div class="horse horse-{{n}}">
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
        }
      </div>

      <main class="max-w-7xl mx-auto px-6 py-8">
        @if (race()) {
          <div class="flex items-center gap-4 mb-6">
            <div class="flex-1">
              <h1 class="text-3xl font-bold text-white">{{ race()!.title }}</h1>
              @if (race()!.description) {
                <p class="text-gray-400 mt-1">{{ race()!.description }}</p>
              }
            </div>
            <button
              (click)="handleLike()"
              class="flex items-center gap-2 bg-emerald-700/30 hover:bg-emerald-700/50 text-emerald-400 px-4 py-2 rounded-lg transition-all"
            >
              <i class="pi pi-heart-fill"></i>
              <span class="font-semibold">{{ race()!.like_count }}</span>
            </button>
          </div>

          <div class="grid grid-cols-1 lg:grid-cols-3 gap-8">
            <div class="lg:col-span-2">
              <div class="card-dark overflow-hidden">
                @if (race(); as r) {
                  @if (r.is_stumped && r.summary_path && !showFullVideo()) {
                    <video
                      controls
                      autoplay
                      class="w-full aspect-video bg-black"
                      [src]="'http://localhost:8000' + r.summary_path.replace('./', '/')"
                    ></video>
                  } @else {
                    <video
                      controls
                      autoplay
                      class="w-full aspect-video bg-black"
                      [src]="'http://localhost:8000' + r.video_path.replace('./', '/')"
                    ></video>
                  }
                }
              </div>

              @if (race()!.is_stumped) {
                <div class="mt-4 flex flex-col sm:flex-row items-start sm:items-center gap-4">
                  <div class="card-dark p-4 border-gold-500/30 flex items-center gap-3 flex-1">
                    <i class="pi pi-star-fill text-gold-500 text-xl"></i>
                    <div>
                      <h3 class="font-semibold text-gold-500">
                        {{ showFullVideo() ? 'Full Race Video' : 'Highlight Playing' }}
                      </h3>
                      <p class="text-sm text-gray-400">
                        {{ showFullVideo() ? 'Showing the full race recording.' : 'Playing the summary highlight.' }}
                      </p>
                    </div>
                  </div>

                  <button
                    (click)="toggleVideo()"
                    class="bg-red-600 hover:bg-red-500 text-white font-bold py-3 px-6 rounded-lg transition-all shadow-lg hover:shadow-red-600/30 whitespace-nowrap"
                  >
                    @if (showFullVideo()) {
                      <i class="pi pi-star mr-1"></i> Show Highlight
                    } @else {
                      <i class="pi pi-video mr-1"></i> Show Full Video
                    }
                  </button>
                </div>
              }
            </div>

            <div class="lg:col-span-1">
              <div class="card-dark p-6 sticky top-24">
                <h2 class="text-xl font-bold text-white mb-4">
                  <i class="pi pi-comments mr-2 text-emerald-500"></i>Live Comments
                </h2>

                <form (ngSubmit)="addComment()" class="mb-4">
                  <div class="flex gap-2">
                    <input
                      type="text"
                      [(ngModel)]="newComment"
                      name="comment"
                      required
                      class="input-dark flex-1"
                      placeholder="Add a comment..."
                    />
                    <button type="submit" class="btn-primary">
                      <i class="pi pi-send"></i>
                    </button>
                  </div>
                </form>

                <div class="space-y-4 max-h-[500px] overflow-y-auto pr-2">
                  @for (comment of commentService.comments(); track comment.id) {
                    <div class="border-b border-gray-800 pb-3 last:border-0">
                      <div class="flex items-center gap-2 text-sm mb-1">
                        <span class="text-gold-500 font-medium">{{ comment.username }}</span>
                        <span class="text-gray-500">{{ comment.timestamp | date: 'shortTime' }}</span>
                      </div>
                      <p class="text-gray-300 text-sm">{{ comment.text }}</p>
                    </div>
                  } @empty {
                    <p class="text-gray-500 text-center py-4">No comments yet. Be the first!</p>
                  }
                </div>
              </div>
            </div>
          </div>
        } @else {
          <div class="text-center py-16">
            <i class="pi pi-spin pi-spinner text-4xl text-gold-500 mb-4"></i>
            <p class="text-gray-400">Loading race...</p>
          </div>
        }
      </main>
    </div>
  `
})
export class RaceDetailComponent implements OnInit {
  raceService = inject(RaceService);
  commentService = inject(CommentService);
  authService = inject(AuthService);
  route = inject(ActivatedRoute);

  race = signal<Race | null>(null);
  showFullVideo = signal(false);
  newComment = '';

  async ngOnInit() {
    const raceId = Number(this.route.snapshot.paramMap.get('id'));
    await this.raceService.loadRaces();
    const found = this.raceService.races().find(r => r.id === raceId);
    if (found) {
      this.race.set(found);
      await this.commentService.loadComments(raceId);
    }
  }

  goToAdmin() {
    this.authService.currentUser()?.is_admin
      ? location.href = '/admin'
      : null;
  }

  toggleVideo() {
    this.showFullVideo.update(v => !v);
  }

  async handleLike() {
    if (!this.race()) return;
    await this.raceService.likeRace(this.race()!.id);
    await this.raceService.loadRaces();
    const updated = this.raceService.races().find(r => r.id === this.race()!.id);
    if (updated) this.race.set(updated);
  }

  async addComment() {
    if (!this.newComment.trim() || !this.race()) return;
    const comment = await this.commentService.addComment(this.race()!.id, this.newComment);
    const current = this.commentService.comments();
    this.commentService.comments.set([...current, comment]);
    this.newComment = '';
  }

  logout() {
    this.authService.logout();
    location.href = '/login';
  }
}
