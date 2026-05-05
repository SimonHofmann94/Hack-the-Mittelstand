import { Injectable, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { Race } from '../models';

@Injectable({ providedIn: 'root' })
export class RaceService {
  private apiUrl = 'http://localhost:8000/api/races';
  races = signal<Race[]>([]);

  constructor(private http: HttpClient) {}

  async loadRaces() {
    const races = await firstValueFrom(this.http.get<Race[]>(this.apiUrl));
    this.races.set(races);
  }

  async loadAdminRaces() {
    const races = await firstValueFrom(this.http.get<Race[]>(`${this.apiUrl}/admin`));
    this.races.set(races);
  }

  async uploadRace(title: string, file: File): Promise<Race> {
    const formData = new FormData();
    formData.append('title', title);
    formData.append('file', file);
    const race = await firstValueFrom(this.http.post<Race>(this.apiUrl, formData));
    return race;
  }

  async likeRace(raceId: number): Promise<Race> {
    const race = await firstValueFrom(this.http.post<Race>(`${this.apiUrl}/${raceId}/like`, {}));
    return race;
  }

  async callStump(raceId: number): Promise<Race> {
    const race = await firstValueFrom(this.http.post<Race>(`${this.apiUrl}/${raceId}/stump`, {}));
    return race;
  }

  async hideRace(raceId: number): Promise<void> {
    await firstValueFrom(this.http.delete(`${this.apiUrl}/${raceId}`));
  }

  async updateRace(raceId: number, data: { title?: string; description?: string }): Promise<Race> {
    const race = await firstValueFrom(this.http.put<Race>(`${this.apiUrl}/${raceId}`, data));
    return race;
  }
}
