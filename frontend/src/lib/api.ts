import type { JobResponse } from "@/types/api";


const BASE_URL = "/api";

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    // Read the body once as text, then try to parse as JSON
    const raw = await res.text();
    let detail = `HTTP ${res.status}`;
    try {
      const body = JSON.parse(raw);
      detail = body.detail ?? JSON.stringify(body);
    } catch {
      detail = raw || detail;
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

/**
 * POST /jobs — upload an image and receive a job_id immediately.
 */
export async function uploadImage(file: File): Promise<JobResponse> {
  const form = new FormData();
  form.append("file", file);

  const res = await fetch(`${BASE_URL}/jobs`, {
    method: "POST",
    body: form,
  });
  return handleResponse<JobResponse>(res);
}

/**
 * GET /jobs/:id — poll the current state of a job.
 */
export async function getJob(jobId: string): Promise<JobResponse> {
  const res = await fetch(`${BASE_URL}/jobs/${jobId}`, {
    cache: "no-store",
  });
  return handleResponse<JobResponse>(res);
}

/**
 * GET /jobs — list recent jobs (newest first).
 */
export async function listJobs(limit = 10): Promise<JobResponse[]> {
  const res = await fetch(`${BASE_URL}/jobs?limit=${limit}`, {
    cache: "no-store",
  });
  return handleResponse<JobResponse[]>(res);
}
