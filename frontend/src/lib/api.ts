import axios, { AxiosError } from "axios";

import type { RunTurnRequest, RunTurnResponse } from "../types";

const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const fallbackBaseUrls = [
  configuredBaseUrl,
  "http://localhost:8000",
  "http://127.0.0.1:8000",
  "http://localhost:8001",
  "http://127.0.0.1:8001"
].filter((value, index, all) => all.indexOf(value) === index);

let activeBaseUrl = configuredBaseUrl;

export const apiClient = axios.create({
  baseURL: activeBaseUrl,
  timeout: 120000
});

function getStatus(error: unknown): number | null {
  if (error && typeof error === "object") {
    const maybeAxios = error as AxiosError;
    if (typeof maybeAxios.response?.status === "number") {
      return maybeAxios.response.status;
    }
  }
  return null;
}

export async function postRunTurn(payload: RunTurnRequest): Promise<RunTurnResponse> {
  let lastError: unknown = null;

  for (const baseUrl of fallbackBaseUrls) {
    try {
      const response = await axios.post<RunTurnResponse>(`${baseUrl}/api/v1/run-turn`, payload, {
        timeout: apiClient.defaults.timeout
      });
      activeBaseUrl = baseUrl;
      apiClient.defaults.baseURL = baseUrl;
      return response.data;
    } catch (error) {
      lastError = error;
      const status = getStatus(error);
      if (status !== 404) {
        throw error;
      }
    }
  }

  throw lastError;
}
