# Hifield zero-cost preview deployment

## What is available at $0

- **Cloudflare Pages Free** can host the React/Vite studio UI.
- **Supabase Free** is already configured for durable database and private media. Current published allowances include a 500 MB database, 1 GB Storage and 5 GB egress; inactive free projects may pause after one week.
- **Render** has a free web-service offering, but the connected Render workspace API returned `need_payment_info` for this workspace even when the service was explicitly set to `plan: free`. No Render service was created and no billing was enabled.
- Hugging Face Docker Spaces are not a no-subscription alternative: current official docs say Docker/Gradio Spaces require a paid subscription even when selecting CPU Basic.

## Deploy the frontend on Cloudflare Pages

1. Open the Cloudflare dashboard and choose **Workers & Pages → Create → Pages → Connect to Git**.
2. Select `Haseebriasat7767/Hifield`, branch `main`.
3. Set framework preset to **Vite**.
4. Set build command to `npm run build`.
5. Set build output directory to `dist`.
6. Set environment variable `VITE_HIFIELD_DEMO_MODE=true`.
7. Leave `VITE_HIFIELD_API_URL` unset until a backend URL is available.
8. Deploy. The preview UI will show a banner explaining that authentication and cloud generation are not connected.

## Connecting the backend later

When a no-card FastAPI host is available, set:
- `VITE_HIFIELD_API_URL` to the HTTPS API origin in Cloudflare Pages.
- `HIFIELD_PUBLIC_BASE_URL` to the Pages origin in the API host.
- `HIFIELD_CORS_ORIGINS` to the exact Pages origin.
- Supabase service-role and AI-provider credentials as secrets in the API host dashboard only. Never put these in Vite variables or browser code.

Then set `VITE_HIFIELD_DEMO_MODE=false` and redeploy the Pages site.

## Limits and production status

This deploys the UI only. It does not deploy the FastAPI API, independent orchestration worker, FFmpeg worker, or AI providers. Demo mode deliberately bypasses sign-in and must not be used for real customer data. Local browser data is not a durable multi-user store.

Supabase Free quotas and inactivity pause apply. AI model providers can charge separately. This is a public UI preview, not a production-ready Hifield service.

References:
- Cloudflare Pages limits: https://developers.cloudflare.com/pages/platform/limits/
- Supabase pricing and quotas: https://supabase.com/pricing
- Render free services: https://render.com/hosting/docker
- Hugging Face Spaces requirements: https://huggingface.co/docs/hub/spaces-overview
