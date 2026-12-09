# Usage report: last 30 days, 142 sessions (claude: 118, antigravity: 24)

## Token and prompt-cache summary
  Prompt tokens (total):  48,210,400
  Cache read tokens:      43,871,500  (91.0% cache hit rate)
  Uncached + cache write: 4,338,900
  Output tokens:          612,300

## MCP calls by server
   3052  claude-in-chrome
    418  supabase
    194  postgres
     87  github
     41  vercel

## Browser calls by action
   1362  computer:screenshot  text 0 KB, images 1362
    614  navigate  text 24 KB, images 0
    488  computer:left_click  text 12 KB, images 0
    312  get_page_text  text 1180 KB, images 0
    276  javascript_tool  text 92 KB, images 0

Screenshots total: 1362  (each stays in context for the rest of its session)

## Most visited sites (repeats are script candidates)
    384  localhost:3000
     72  supabase.com
     49  github.com
     31  vercel.com

## Skills used
     19  frontend-design
     14  supabase-postgres-best-practices
      9  next-best-practices
      6  leanroot

## Installed skills vs actual use
- Installed skills found: 54 (54 always-on in context, ~4,820 tokens/session)
- Unused always-on skills in this window: 50 (~4,410 tokens/session)

## Configured MCP servers with no calls in this window
- linear
- slack
- sentry
- notion
- stripe
- cloudflare
- context7
- broken-local-tunnel

## Failing MCP servers (each can cost a startup timeout every session)
- broken-local-tunnel

## Top actions to cut waste
1. Fix or disable 1 failing MCP server(s) (broken-local-tunnel): each broken server can add a ~30 s startup timeout to every session.
2. Cut screenshot accumulation (1362 screenshots in this window; every screenshot stays in history and is re-sent on later turns): enable hooks/cap-screenshot.py (scale 0.5) and delegate >3-step browser flows to agents/browser.md.
3. Automate repeated browser visits to localhost:3000 (384 navigations): a local Playwright check or curl/API script runs faster at 0 token cost.
