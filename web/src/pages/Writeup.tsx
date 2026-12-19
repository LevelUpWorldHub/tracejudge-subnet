import { useData } from "../data";
import { renderMarkdownSafe } from "../safe";

export default function Writeup() {
  const { data } = useData<string>("WRITEUP.md", true);
  if (!data) return <div className="card">Loading…</div>;
  // Markdown is rendered with raw HTML escaped and link schemes allowlisted (security gate check 11).
  return <div className="card prose" dangerouslySetInnerHTML={{ __html: renderMarkdownSafe(data) }} />;
}
