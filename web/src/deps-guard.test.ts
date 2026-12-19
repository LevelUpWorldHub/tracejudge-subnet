import { describe, it, expect } from 'vitest';
import lockJson from '../package-lock.json';

// Regression guard for 6383619 (fix(deps)): the lockfile must never resolve a patched
// dependency back to a vulnerable version. Minimum safe versions per major line,
// taken from the lockfile as fixed in 6383619.
const MIN_SAFE: Record<string, string> = {
  "@vitejs/plugin-react@5": "5.2.0",
  "vite@7": "7.3.8",
  "vitest@5": "5.1.2"
};

const cmp = (a: string, b: string): number => {
  const x = a.split(/[.-]/).map((n) => parseInt(n, 10) || 0);
  const y = b.split(/[.-]/).map((n) => parseInt(n, 10) || 0);
  for (let i = 0; i < 3; i++) if ((x[i] ?? 0) !== (y[i] ?? 0)) return (x[i] ?? 0) - (y[i] ?? 0);
  return 0;
};

const lock = lockJson as unknown as { packages: Record<string, { version?: string }> };

describe('dependency security regression (6383619)', () => {
  it('no patched dependency resolves below its minimum safe version', () => {
    const bad: string[] = [];
    for (const [p, v] of Object.entries(lock.packages)) {
      if (!p || !v.version) continue;
      const name = p.split('node_modules/').pop() as string;
      const major = v.version.split('.')[0];
      const min = MIN_SAFE[name + '@' + major];
      if (min && cmp(v.version, min) < 0) bad.push(p + '@' + v.version + ' < ' + min);
    }
    expect(bad).toEqual([]);
  });

  it('lockfile still contains every guarded package line', () => {
    const seen = new Set<string>();
    for (const [p, v] of Object.entries(lock.packages)) {
      if (!p || !v.version) continue;
      seen.add(p.split('node_modules/').pop() + '@' + v.version.split('.')[0]);
    }
    const missing = Object.keys(MIN_SAFE).filter((k) => !seen.has(k));
    expect(missing).toEqual([]);
  });
});
