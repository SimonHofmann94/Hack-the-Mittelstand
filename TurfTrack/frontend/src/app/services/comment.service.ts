import { Injectable, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { Comment } from '../models';

@Injectable({ providedIn: 'root' })
export class CommentService {
  private apiUrl = 'http://localhost:8000/api/races';
  comments = signal<Comment[]>([]);

  constructor(private http: HttpClient) {}

  async loadComments(raceId: number) {
    const comments = await firstValueFrom(this.http.get<Comment[]>(`${this.apiUrl}/${raceId}/comments`));
    this.comments.set(comments);
  }

  async addComment(raceId: number, text: string): Promise<Comment> {
    const comment = await firstValueFrom(
      this.http.post<Comment>(`${this.apiUrl}/${raceId}/comments`, { text })
    );
    return comment;
  }
}
