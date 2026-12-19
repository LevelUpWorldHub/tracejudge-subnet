import { useEffect, useState } from "react";

const RAW_BACKEND = (import.meta.env.VITE_BACKEND_URL as string | undefined) || undefined;
// "same-origin" = the API is served next to the app (Vercel deployment: /api/* is a Python function).
export const BACKEND: string | undefined = RAW_BACKEND === "same-origin" && typeof window !== "undefined" ? window.location.origin : RAW_BACKEND;

const cache: Record<string, Promise<any>> = {};
export function loadData<T = any>(name: string, text = false): Promise<T> {
  const url = `${import.meta.env.BASE_URL}data/${name}`;
  cache[url] ??= fetch(url).then((r) => {
    if (!r.ok) throw new Error(`${name}: HTTP ${r.status}`);
    return text ? r.text() : r.json();
  });
  return cache[url];
}

export function useData<T = any>(name: string, text = false): { data?: T; error?: string } {
  const [s, set] = useState<{ data?: T; error?: string }>({});
  useEffect(() => {
    loadData<T>(name, text).then((data) => set({ data }), (e) => set({ error: String(e) }));
  }, [name, text]);
  return s;
}
