// Minimal Node typings for the security gate test (web/tsconfig has no @types/node).
declare module "node:fs" {
  export function existsSync(path: string): boolean;
  export function readdirSync(path: string): string[];
  export function readFileSync(path: string, encoding: string): string;
  export function statSync(path: string): { isDirectory(): boolean; size: number };
}
declare module "node:path" {
  export function join(...parts: string[]): string;
}
declare const __dirname: string;
