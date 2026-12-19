// Pre-launch security gate check 11: never render untrusted HTML or non-http(s) links.
import { marked } from "marked";

const ESC: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const escapeHtml = (s: string) => s.replace(/[&<>"']/g, (c) => ESC[c]);

/** Allow only http(s) and same-document links; anything else (javascript:, data:, vbscript:) becomes "#". */
export function safeHref(url: unknown): string {
  const u = String(url ?? "").trim();
  if (u.startsWith("#") || u.startsWith("/")) return u.startsWith("//") ? "#" : u;
  try {
    const p = new URL(u);
    return p.protocol === "http:" || p.protocol === "https:" ? p.href : "#";
  } catch {
    return "#";
  }
}

/** Markdown to HTML with raw HTML escaped (no <script>, no on* handlers) and unsafe link/image schemes neutralized. */
export function renderMarkdownSafe(md: string): string {
  const renderer = new marked.Renderer();
  renderer.html = ({ text }: { text: string }) => escapeHtml(text);
  const link = renderer.link.bind(renderer);
  renderer.link = (tok: any) => link({ ...tok, href: safeHref(tok.href) });
  const image = renderer.image.bind(renderer);
  renderer.image = (tok: any) => image({ ...tok, href: safeHref(tok.href) });
  return marked.parse(md, { renderer, async: false }) as string;
}
