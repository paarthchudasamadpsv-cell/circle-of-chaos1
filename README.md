# Circle of Chaos — simple Vercel app

Participants draw a circle and get a score/refund. Organisers can unlock a small dashboard to adjust scoring weights/tolerances and see the shared rounds-completed count. The app stores **only** those settings and that one counter. It does not save participant entries, IDs, or drawings.

## Publish it

1. Download and extract the ZIP package.
2. Create a GitHub repository and upload the extracted files so `app.py`, `index.html`, `requirements.txt`, and `vercel.json` are at the repository top level.
3. Open [Vercel New Project](https://vercel.com/new), sign in with GitHub, and import that repository.
4. In Vercel, add the environment variable `CODATA_ADMIN_PIN` and set a private organiser PIN.
5. Deploy. Vercel gives you the website link when deployment finishes.
6. In that Vercel project, open **Storage** and add **Upstash Redis** using its Free plan. The app uses it only for the shared settings and round count. Vercel adds its connection variables automatically; redeploy if asked. [Vercel's Upstash connection guide](https://upstash.com/docs/redis/howto/vercelintegration).
7. Open the site and tap **Organisers**. Enter the PIN to see the count, change the three component weights/tolerances, and set the refund amount for each score band (0–9, 10–19, and so on through 90–100).

Upstash currently describes a free tier with up to 500,000 commands per month; the service has limits and may change its plan terms. [Upstash free tier information](https://upstash.com/blog/redis-new-pricing). This app uses only a few commands per attempt, dashboard visit, or settings save.

## Important

- The round counter increases after each successfully analysed drawing. It does not record who drew it or any individual score.
- Refund bands start with the existing payouts. Organisers can change each amount from ₹0 to ₹30; saved changes apply to new circles.
- Changing weights changes the scoring balance; they must total 100%. Higher tolerance values are more forgiving.
- The previous Vercel error happened because Vercel did not accept `api.py` as the FastAPI entrypoint in this project. This package uses `app.py`, which Vercel documents as a supported entrypoint.
- Vercel Hobby is restricted to personal, non-commercial use. Since this is a fundraiser, check with Vercel whether the event is allowed before relying on the free plan. [Vercel Hobby rules](https://vercel.com/docs/plans/hobby).
- The scoring has not been calibrated against a representative sample of real participant drawings. Synthetic checks are technical tests only.
