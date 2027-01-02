export const words = (t) => t.split(/\s+/).filter(Boolean).length;
export const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

// Crawled links are untrusted, so only ordinary web links are ever clickable.
export function safeUrl(url) {
  try {
    const u = new URL(url);
    return u.protocol === 'https:' || u.protocol === 'http:' ? u.href : null;
  } catch { return null; }
}

// The API has one "content" field. A post keeps its title there as a first line starting with "# ".
export function splitPost(content = '') {
  const m = content.match(/^\s*# +(.+?)\s*(?:\n+|$)/);
  return m ? { title: m[1], body: content.slice(m[0].length) } : { title: '', body: content };
}
export const joinPost = (title, body) => (title.trim() ? `# ${title.trim()}\n\n${body}` : body);

// Accepts @name, name, name.substack.com and substack.com/@name
export function parseHandle(input) {
  const raw = input.trim();
  const at = raw.match(/^(?:https?:\/\/)?(?:www\.)?substack\.com\/@([\w-]+)/i);
  if (at) return { handle: at[1], type: 'user' };
  const sub = raw.match(/^(?:https?:\/\/)?([\w-]+)\.substack\.com(?:[/?#]|$)/i);
  if (sub && !/^(www|open)$/i.test(sub[1])) return { handle: sub[1], type: 'publication' };
  const bare = raw.match(/^@?([\w-]+)$/);
  return bare ? { handle: bare[1], type: null } : null;
}
