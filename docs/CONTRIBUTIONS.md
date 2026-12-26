# Community data enrichment and moderation

The MVP imports 582 source candidates, not 582 verified operating PGs. Users can improve **existing open-data listings** from their detail panel. Fictional demo records are never eligible. This is a separate community overlay, not a rewrite of the licensed original snapshots.

## Activate on Supabase (one-time)

1. Follow [account setup](ACCOUNTS.md), including `supabase/migrations/001_accounts.sql`.
2. In the same project's Supabase SQL Editor, run the complete [002_contributions.sql](../supabase/migrations/002_contributions.sql). It creates the trusted current listing ID/city catalog, moderation tables, RLS, grants and RPCs. It is idempotent. No service-role key is needed in Vercel.
3. Sign up for PGSweetPG with the intended moderator account; confirm the email and sign in.
4. As project owner, run this in the SQL Editor (replace the placeholder yourself):

```sql
insert into public.pg_moderators(user_id)
select id from auth.users
where lower(email) = lower('YOUR_ADMIN_EMAIL')
  and email_confirmed_at is not null
on conflict do nothing;

select u.email, m.granted_at
from public.pg_moderators m
join auth.users u on u.id = m.user_id;
```

The confirmation query must show your account. Never add a service/secret key, password or personal admin email to this public repository. To remove an administrator, delete their allowlist row by UUID in the SQL Editor. UI updates on opening the account; public data probe and overlay refresh within approximately 20 seconds per warm process.

## End-to-end usage

- Choose **Open-data prospects** → property details → **Suggest an update**. Submit one field with an observation date, evidence category and private reviewer note. Supported fields: rent, deposit, room type, gender eligibility, vacancy, available amenities, and map coordinates (click the map or enter coordinates).
- Account → **My suggestions**: view pending, approved, rejected or revoked status and review reason. The public never sees pending submissions, notes, email, user ID or moderator identity.
- Moderator account → **Review community submissions**. Verify evidence independently, compare original and published facts, enter a reason and approve/reject. An approved fact becomes visible in the detail evidence section and immediately eligible for ranking on refresh; revoke removes only that active fact and restores the source field. A moderator cannot approve their own suggestion.
- Test with two confirmed accounts: submit a rent and Wi-Fi value, confirm the guest result stays unchanged; use the moderator account to approve them, then reload the search with a budget and Wi-Fi requirement. Correct a map pin and confirm the pin and straight-line distance update. Verify that a normal account has no review access. Revoke a fact and confirm it no longer influences ranking.

## Data model and security

`pg_listing_catalog` contains only source listing IDs and cities; `pg_contributions` stores typed evidence and review state; `pg_listing_facts` contains the current published overlay; `pg_moderators` is a private operator-managed allowlist; `pg_entity_reviews` stores moderator-only identity decisions. IDs are validated against the catalog. All direct writes are denied to API users; security-definer RPCs with an empty search path validate role, state, value and observation date again inside a transaction. Same-origin account API guards and private HTTP-only tokens are inherited from account storage. Users read only their own submissions, moderators read the queue, anonymous users can read only the public fact columns. Pending per field per user is unique; each user has up to 10 pending suggestions and 20 submissions per day. Evidence notes must not contain private contact or resident details.

Public field metadata includes the reported value, evidence category, observed and approved dates. Reports do not establish that a venue is genuine, that a room is available right now, or that an owner is verified. Administrators are accountable for manual review. There is no automatic approval by Gemini.

| Attribute | Freshness window |
| --- | --- |
| Rent, deposit | 90 days |
| Vacancy | 14 days |
| Amenities, room type, gender eligibility | 180 days |
| Coordinate corrections | No automatic expiry |

These windows are conservative heuristic choices, not learned confidence estimates. Stale facts are shown as old evidence but treated as unknown in filters/ranking; a newer observation cannot be overwritten by an older one. Approved coordinates update map pins, office distance and nearest available Wikidata metro coordinates. Approximate city bounds prevent gross coordinate errors, not incorrect street-level pins. Vacancies are displayed as reports; availability is not yet a dedicated filter and actual inventory is not guaranteed. Rent is a single per-person monthly report; room-category price vectors are future work. Source attribution stays intact. If the public overlay cannot be fetched, the app explicitly falls back to base records.

For new legitimate imports, regenerate the trusted catalog upsert via `python scripts/generate_catalog_sql.py` and apply it through the SQL Editor. Keep stable IDs; review source terms, licensing and deduplication before expanding scope. The upstream snapshot is not replaced by user contributions.

## Entity resolution research

The moderator's **Find possible duplicates** feature uses city blocking with shared normalized tokens or character trigrams, followed by weighted sequence similarity, cosine trigram similarity and token Jaccard. A distance-based corroboration term and exact locality signal supplement name similarity. Known coordinates >1 km apart are excluded; missing coordinates require stronger name similarity. Scores rank possible pairs, **not calibrated match probabilities**. Reviewers record same/different decisions with reasons, creating a future labeled set. No automatic merging or copying attributes across IDs occurs. Evaluate precision/recall on independently labeled city-stratified pairs before training or enabling merges; collect uncertain/hard negative examples rather than treating every noncandidate as negative. Existing pairwise preference learning is separate.

## Validation

- `python -m unittest discover -s tests -v` covers typed validation, expiry, source immutability, ranking/chat integration, route authorization and entity candidate behavior.
- `npm ci --prefix tests/sql && node tests/sql/moderation_rls.mjs` runs the migrations in embedded PostgreSQL with simulated Supabase roles and checks RLS, admin authorization, no self-approval, publication/revocation, conflict and private identity review.
- `python tests/e2e/browser_moderation.py` tests the Chromium interaction using a simulated account and contribution backend. It does not certify production authentication, PostgREST or actual evidence quality.
