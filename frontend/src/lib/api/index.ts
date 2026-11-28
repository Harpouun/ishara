import { MOCK_MODE } from "@/lib/settings";
import { httpApi } from "./client";
import { mockApi } from "./mock";
import type { IsharaApi } from "./types";

export const api: IsharaApi = MOCK_MODE ? mockApi : httpApi;

export * from "./types";
