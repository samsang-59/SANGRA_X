# CN Design

How the browser, terminal, server and AI provider talk over the network. All numbers are starting values, to be checked by testing.

![Network connections](cn_net.png)

## 1. Live steps: SSE

The server sends many step messages, you send only a few. So **SSE** (one direction, server to browser) is used. Your actions are normal `POST` requests.

- Every step is **saved in the database** with a number: `run_id, step_no, message`.
- Each SSE message carries that number as its `id`. The **browser** remembers the last one it received.
- Automatic reconnect sends `Last-Event-ID`. A connection opened by code sends `?after=N`. After a page reload, `after=0`.
- A ping (`: ping`) every **20 sec**, so a silent connection is not closed (assumed idle limit 60 sec).
- When a run **pauses**, the server sends `waiting` and the browser calls `close()`. After your reply it opens `/events?after=N`.

```
you see steps 1..5 -> internet drops -> server saves 6, 7, 8
reconnect "last = 5" -> server sends 6, 7, 8, then new steps
```

## 2. Login token

| Client | How the token is sent |
|---|---|
| Web | Cookie: `HttpOnly`, `SameSite`, `Secure`, over HTTPS |
| Terminal | `Authorization` header |

The auth middleware accepts either. A script on the page cannot read an `HttpOnly` cookie. `SameSite` blocks most CSRF. `POST /logout` makes the server clear the cookie.

## 3. Protecting login (brute force)

| Count | Limit of failed tries | Then |
|---|---|---|
| Same email from the same IP | 5 | Wait 15 min (429) |
| Any emails from one IP | 10 | Wait 15 min (429) |

Counts are saved in the database. A successful login clears that email's count. People sharing one Wi-Fi share one IP, so they share the IP limit.

## 4. Uploading a project

- The browser or terminal sends **one ZIP**. You still pick a folder.
- **Left out:** `target/` (Maven builds it again), `.git/`, editor folders, secret files such as `.env`.
- All or nothing: an interrupted upload is thrown away.

| Check | Limit | When |
|---|---|---|
| ZIP size | 20 MB | While receiving (count bytes, don't trust `Content-Length`) |
| Unzipped size | 200 MB | While unzipping (ZIP bomb) |
| Number of files | 5,000 | While unzipping |
| File path | Final path must start with `/runs/{id}/clean/` | Before writing each file (path traversal) |
| Symbolic links | Rejected | While unzipping |

Too large: reply **413** and delete what was written.

## 5. Calls to the AI provider

- Timeout **60 sec** (a normal reply is about 5 sec, assumed).
- **3 retries** with backoff: wait 2, 4, 8 sec. Each try counts as an AI call. Longest total: 4 x 60 + 14 = 254 sec.
- **429** (too many requests): a per-minute limit is waited out and retried. A used-up daily limit switches provider at once.
- **Fallback:** Gemini, then Groq, then OpenRouter. The timeout and retries apply to each.
- All three providers fail: the run **pauses** and frees its slot. `POST /runs/{id}/retry` puts it at the back of the queue, and it continues from the last completed step. No reply in 4 hours: it expires.
- The user sees "The AI service is not responding". The exact error goes to the server log.

## 6. New endpoints

| Request | Purpose |
|---|---|
| `GET /runs/{id}/events` | Live steps (SSE), with the ownership check |
| `POST /runs/{id}/retry` | Retry after the AI service failed |
| `POST /logout` | Clear the login cookie |
