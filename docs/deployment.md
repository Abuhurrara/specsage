# Deploying a free demo

This puts SpecSage online with free plans. It suits a demo or a portfolio, not a business
that depends on it: see [the limits](#limits-of-the-free-plans).

| Part | Service |
| --- | --- |
| Website | Vercel |
| API and document worker | Render, as one service |
| Database | Neon, PostgreSQL with pgvector |

Keep the database address and the API key out of Git and out of messages. Enter them only
on the Render page that asks for them.

## 1. Database

1. Create a Neon project in Frankfurt (AWS Europe Central 1), close to the API.
2. Open **Connect**, turn **Connection pooling** off and copy the address. It starts with
   `postgresql://`.

## 2. API

1. In Render, choose **New > Blueprint** and select the repository. Render reads
   `render.yaml`.
2. Enter the values that it asks for:

   | Setting | Value |
   | --- | --- |
   | `DATABASE_URL` | The address from Neon |
   | `GEMINI_API_KEY` | Your Gemini key |
   | `FRONTEND_ORIGINS` | The address of the website, such as `https://specsage.vercel.app`, without a `/` at the end |
   | `SIGNUP_ENABLED` | `true` for now |

3. After the first deploy, open `/health` on the new address. It should show
   `"status":"ok"` and `"ai_configured":true`.

The service applies database migrations when it starts.

## 3. Website

1. In Vercel, import the repository and set **Root Directory** to `frontend`.
2. Add the environment variable `BACKEND_URL` with the Render address, without a `/` at the
   end. It is built into the site, so redeploy after changing it.
3. If the final address differs from `FRONTEND_ORIGINS`, correct that setting in Render.
   Otherwise every sign-in is refused.

## 4. Close sign-ups

Create your own account, then set `SIGNUP_ENABLED` to `false` in Render. Strangers can then
no longer use your AI allowance. Invitations still work.

## Limits of the free plans

Plans change, so check the pages of each service.

- **Waking up.** Render stops a free service after 15 minutes without visitors. The next
  visit waits for it to start. Documents are processed only while it is awake, and continue
  where they stopped.
- **Slow processing.** The free machine has a tenth of a processor, so a document takes
  minutes instead of seconds.
- **Shared hours.** All free Render services in a workspace share 750 hours a month.
- **Vercel's Hobby plan** allows only personal, non-commercial use.
- **Gemini's free tier** may use submitted content to improve Google's products. Upload
  only documents that are not confidential.
- **Shared limits by address.** Requests reach the API through Vercel and Render, so all
  visitors count as one address for the limits on sign-ups and sign-in attempts. Set
  `TRUSTED_PROXY_COUNT` only if you know how many proxies add to `X-Forwarded-For`. With the
  wrong number, callers could avoid the limits.
