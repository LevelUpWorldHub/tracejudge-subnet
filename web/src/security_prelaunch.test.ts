// 14-point pre-launch security gate: frontend checks (3, 11, 13). Backend checks live in backend/tests/test_security_prelaunch.py.
import { describe, expect, it } from "vitest";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { escapeHtml, renderMarkdownSafe, safeHref } from "./safe";

const XSS = ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "<svg onload=alert(1)>"];

describe("check 11: XSS escaping", () => {
  it("escapes raw HTML in markdown and strips script execution", () => {
    for (const p of XSS) {
      const html = renderMarkdownSafe(`hello\n\n${p}\n`);
      expect(html).not.toMatch(/<script|<img[^>]*onerror|<svg[^>]*onload/i);
      expect(html).toContain("&lt;");
    }
  });
  it("neutralizes javascript:/data: links in markdown and hrefs", () => {
    expect(renderMarkdownSafe("[x](javascript:alert(1))")).not.toContain("javascript:");
    expect(renderMarkdownSafe("![x](data:text/html;base64,PHNjcmlwdD4=)")).not.toContain("data:text/html");
    expect(safeHref("javascript:alert(1)")).toBe("#");
    expect(safeHref("  JaVaScRiPt:alert(1)")).toBe("#");
    expect(safeHref("//evil.example")).toBe("#");
    expect(safeHref("https://docs.bittensor.com/x")).toBe("https://docs.bittensor.com/x");
    expect(escapeHtml(`"'<>&`)).toBe("&quot;&#39;&lt;&gt;&amp;");
  });
  it("keeps normal markdown rendering intact", () => {
    const html = renderMarkdownSafe("# Title\n\nSome **bold** and [link](https://example.com).");
    expect(html).toContain("<h1");
    expect(html).toContain("<strong>bold</strong>");
    expect(html).toContain('href="https://example.com/"');
  });
  it("no raw innerHTML anywhere and dangerouslySetInnerHTML only via the sanitizer", () => {
    const walk = (d: string): string[] => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));
    for (const f of walk(join(__dirname)).filter((f) => /\.tsx?$/.test(f) && !f.endsWith(".test.ts"))) {
      const src = readFileSync(f, "utf8");
      expect(src, f).not.toMatch(/\.innerHTML\s*=/);
      for (const m of src.matchAll(/dangerouslySetInnerHTML=\{\{\s*__html:\s*([^}]+)\}\}/g)) expect(m[1], f).toMatch(/^renderMarkdownSafe\(/);
    }
  });
});

const SECRET = /(sk-[A-Za-z0-9]{20,}|sk_live_[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AIza[0-9A-Za-z_-]{30,}|xai-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|SUPABASE_SERVICE_ROLE|postgres(ql)?:\/\/[^\s"']+:[^\s"']+@)/;

describe("checks 3 + 13: no secrets in the browser bundle or public files", () => {
  const roots = [join(__dirname, "..", "public"), join(__dirname, "..", "dist")].filter(existsSync);
  it("scans public/ and dist/ (if built) for secret-looking strings and dotfiles", () => {
    const walk = (d: string): string[] => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));
    for (const r of roots) for (const f of walk(r)) {
      expect(f.split(/[\\/]/).some((seg) => seg === ".env" || seg.startsWith(".env.") || seg === ".git"), f).toBe(false);
      if (statSync(f).size < 20_000_000) expect(SECRET.test(readFileSync(f, "utf8")), f).toBe(false);
    }
  });
  it("only VITE_BACKEND_URL is exposed to the client", () => {
    const walk = (d: string): string[] => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));
    const used = new Set<string>();
    for (const f of walk(__dirname).filter((f) => /\.tsx?$/.test(f))) for (const m of readFileSync(f, "utf8").matchAll(/import\.meta\.env\.(VITE_[A-Z_]+)/g)) used.add(m[1]);
    expect([...used].filter((k) => k !== "VITE_BACKEND_URL")).toEqual([]);
  });
});
