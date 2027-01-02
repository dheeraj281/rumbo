# Rumbo frontend

React pages for Rumbo: log in, create account, review queue, polish a draft, run history, watchlists, keyword lists and schedules.

## Run it

You need Node 20.19 or newer, and your backend on port 8000.

```bash
npm ci
npm run dev
```

Open http://localhost:5173. Requests to `/api` and `/auth` are forwarded to your backend, so the login cookie works without any CORS setup.

## See it without the backend

Stop your backend, then run these in two terminals. Any email and password will log you in.

```bash
npm run mock
npm run dev
```

If a page works here but not with your backend, the problem is in the backend's response.

## Settings

- `src/config.js`: time zone, and whether your API sends times in UTC
- `.env.example`: copy to `.env` if your backend isn't on port 8000

## Where things are

| Path | What it holds |
|---|---|
| `src/pages/` | One file per page |
| `src/components/` | Menu, draft card, shared list page |
| `src/api.js` | Every API call and all error handling |
| `src/styles.css` | All styling, taken from the design |
| `mock/server.mjs` | The stand-in backend, for development only |

## What the backend still needs

The pages work without these, but the parts of the design that depend on them stay hidden.

| Add this | To get this |
|---|---|
| `draft_type` in `POST /api/polish/save` (the pages already send it) | A polished post or comment lands in the right tab |
| `relevance_score` (0 to 1) in `GET /api/drafts` | Relevance bar, and sorting by relevance |
| `key_argument` in `GET /api/drafts` | The post's main argument above each reply |
| `keyword` in `GET /api/drafts` | "Topic" on your own drafts |
| `edited` (true or false) in `GET /api/drafts` | The "Edited" label survives a page refresh |
| Endpoints to rename a list | Editable list names |
| Sign-in link and password reset endpoints | Those two links on the login page |

Post titles need no new column. A post whose content starts with `# Title` shows that line as its title.
