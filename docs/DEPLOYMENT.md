# Deploying Avirta

Avirta runs on **Google Cloud Run** (service `avirta`, region `us-central1`) and
is deployed only through **Cloud Build**: a push to the `main` branch on
GitHub starts the Cloud Build trigger, which runs [`cloudbuild.yaml`](../cloudbuild.yaml).
There are no manual deploy scripts; edit `cloudbuild.yaml` to change how the
service is deployed.

What gets uploaded is controlled by [`.gcloudignore`](../.gcloudignore) (tests,
docs, IDE folders and CI config are excluded; runtime data is kept).

The Python version the live site runs on is set in [`.python-version`](../.python-version)
(currently 3.14). Without that file Cloud Run picks the newest Python there is,
and a deploy fails on the day a new Python comes out that a pinned package in
`requirements.txt` (Pillow, for one) has no ready-made build for. Raise the
number only after checking that every package in `requirements.txt` supports it.

## Secrets

Cloud Run reads these from **Secret Manager** (mapped in `cloudbuild.yaml`
`--set-secrets`):

| Secret | Used for |
|--------|----------|
| `OPENAI_API_KEY` | AI option "ChatGPT (OpenAI)" |
| `ANTHROPIC_API_KEY` | AI option "Claude (Anthropic)" |
| `CUSTOM_AI_API_KEY` | AI option "Your own AI key" (read directly from Secret Manager; not in `--set-secrets`) |
| `GITHUB_TOKEN` | Pushing question, report and usage data back to GitHub |
| `SECRET_KEY` | Signs session cookies, so admin logins survive restarts |
| `GOOGLE_CLIENT_ID` | Google sign-in: the OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | Google sign-in: the OAuth client secret |
| `ADMIN_GOOGLE_EMAIL` | The Google account that gets admin access (several: comma separated) |

### Sign-in and admin access

People sign in with Google (`contents/accounts/`). Hosts must sign in to start
a game; players who join from their phones only type a name. There is no admin
password: the Google account named in `ADMIN_GOOGLE_EMAIL` is the admin, and
nobody is admin when that secret is missing. If the two client secrets are
missing, sign-in is hidden and anyone can host (plays then go to one shared
guest counter).

One-time setup in the Google Cloud Console (project `avirta-461720`):

1. **APIs & Services → OAuth consent screen**: app name Avirta, your email as
   support and developer contact, audience External, then publish the app.
   Only the default scopes are used (`openid`, `email`, `profile`), so Google
   needs no review.
2. **APIs & Services → Credentials → Create credentials → OAuth client ID**,
   type **Web application**. Under **Authorised redirect URIs** add the site
   address followed by `/auth/google/callback`, once for every address the
   site is opened at (the Cloud Run `...run.app` address and any custom
   domain), for example `https://YOUR-SITE/auth/google/callback`.
3. Store the three values as secrets:

```bash
printf '%s' 'CLIENT-ID'     | gcloud secrets create GOOGLE_CLIENT_ID     --project=avirta-461720 --data-file=-
printf '%s' 'CLIENT-SECRET' | gcloud secrets create GOOGLE_CLIENT_SECRET --project=avirta-461720 --data-file=-
printf '%s' 'you@gmail.com' | gcloud secrets create ADMIN_GOOGLE_EMAIL   --project=avirta-461720 --data-file=-
```

The Cloud Run service account needs **Secret Manager Secret Accessor** on each
(the same as the existing secrets). The deploy fails if a secret named in
`cloudbuild.yaml` does not exist, so create them before pushing.

If the site is opened at more than one address, or a proxy changes the host,
set `PUBLIC_BASE_URL` (for example `https://avirta.example`) so the return
address sent to Google is always the same.

Running locally with no Google client, the sign-in page offers a **local test
sign-in** instead. It works only from the same computer, never on Cloud Run,
and has admin access.

### Accounts and play counts

Each account has its own data store: a profile (name, email, sign-ins, games
hosted, the questions reported from its games, and room for settings opened to
users later) and its play counts. On Cloud Run (`ACCOUNT_STORE=firestore`)
these are the Firestore collections `accounts`, `account_usage` and
`account_system` in the `avirta-state` database. Locally they are JSON files in
`datastore/accounts/`, which is never committed or deployed.

A question's play count belongs to the account that hosts the game, and it is
written the moment the question is used. A question missing from an account's
counts has never been played by it and counts as 0, so it is among the least
used. The question files hold no counts.

The first time the admin signs in on the live site, the old shared counts (the
`use_count` in the question and photo card files plus the old ledgers in
`datastore/usage/`) are added to the admin account, once. The server then
removes `use_count` from its own data files and syncs them to GitHub; run
`git pull` afterwards. The old ledger files are no longer read or written and
can be deleted from the repository once the admin's counts look right.

### Tests before deploy

`cloudbuild.yaml` runs the whole test suite first (with dummy values in place
of every secret). If any test fails, the build stops and nothing is deployed.

### AI keys

The ChatGPT and Claude keys are managed only in Secret Manager
(`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`); the admin page shows whether each one is
found but never asks for it. To change one, add a new secret version in the Cloud
Console (Security → Secret Manager); the next revision picks it up.

Only the **Your own AI key** option takes a key on the admin page (**Admin → API
Settings → Save key**), stored as a new version of `CUSTOM_AI_API_KEY`. For that,
the Cloud Run service account needs **Secret Manager Secret Version Adder** on
`CUSTOM_AI_API_KEY`, plus **Secret Manager Admin** the first time (or create the
secret once yourself in the console). When running locally, that key goes to the
untracked file `contents/admin_controls/.local_ai_keys.json` instead.

### Photo lookups (Wikipedia)

The AI photo-card generator reads articles and photos from Wikipedia and
Wikimedia Commons. Since 2026 Wikimedia limits requests per minute: 10 for an
app that does not say who runs it, 200 for one whose User-Agent holds a contact
(https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits). Cloud Run shares
its outgoing addresses with other services, so without a contact most lookups
are refused. Set the contact once (a website or an email address you are happy
to show Wikimedia):

```
gcloud run services update avirta --region=us-central1 --project=avirta-461720 --update-env-vars=PHOTO_SOURCE_CONTACT=https://your-site.example
```

It stays across deploys (the build only changes the variables it names). A
refused lookup is waited out and tried again either way, and shows in the
service log as `[photo_sources] ... HTTP 429`.

## Live games survive deploys

Every game room is saved to Firestore (database `avirta-state`, us-central1,
collection `rooms`) after each request that changes it, and a new revision
loads a room from there the first time a player asks for it. So a deploy or an
instance restart no longer ends games in progress: players carry on where they
were. The code is `contents/game_room/room_store.py`; Cloud Run turns it on with
`ROOM_STORE=firestore` and `FIRESTORE_DATABASE=avirta-state` (set in
`cloudbuild.yaml`). Locally and in tests there is no store and rooms stay in
memory, as before.

Rooms untouched for 12 hours are treated as finished, and ending a game deletes
its document. If Firestore is unreachable the game keeps running from memory and
the error is logged.

The service is still pinned to one instance (`--min-instances=1
--max-instances=1`, `--session-affinity`): each instance keeps its own copy of
a room in memory, so two instances serving the same room at once would drift
apart. During the minute a deploy overlaps the old and new revisions, a move
made on the old one after the new one loaded the room can be lost.

The project's `(default)` database is an older, unused Datastore-mode database
in `nam5`; the app does not touch it.

## Syncing app data to GitHub

The running app commits its own data to `main` through one sync
(`contents/admin_controls/github_sync.py`):

- **What:** only what the site needs to load for everyone: questions,
  category tags and photo cards, in one commit. Unchanged files are skipped;
  source code is never pushed from the server, and nothing is deleted on GitHub.
- **Private data is not on GitHub.** Reported questions, game logs
  (`contents/game_events/`), AI batches, the saved AI presets and the old game
  settings file are kept in Firestore (database `avirta-state`, collection
  `admin_files`, one document per file) by
  `contents/admin_controls/private_store.py`, switched on with
  `PRIVATE_STORE=firestore` in `cloudbuild.yaml`. They are saved on the same
  triggers as the GitHub sync. The files the app reads (reports, AI batches,
  presets) are put back on disk when the server starts; game logs are an
  archive and are only read in the Firestore console. The first start copies
  the files shipped with the deploy into the store and records it in
  `admin_files_meta/seeded`.
- **When:** the **Sync to GitHub** button (Admin → Question Management), every
  game end or reset, and whenever questions or reports change. Requests made
  while a sync is running are queued, never dropped.
- **Failures:** each sync retries twice. If it still fails, a pop-up appears
  immediately for admins and for the host who ended the game, the admin log
  records it, and Cloud Logging gets an error tagged `GITHUB_SYNC_FAILED`.
  The data stays on the server and goes out with the next successful sync
  (until the instance restarts).
- Needs `GITHUB_TOKEN` (contents: read & write on the repository).

These commits end in `[skip ci]`, which Cloud Build honours, so they never
redeploy and end games. As a backup, the trigger can also ignore these paths.
In the console: **Cloud Build → Triggers → edit the trigger → Ignored files
filter**, add:

```
contents/questions/**
questionmanagement/reported_questions/**
questionmanagement/ai_generated_questions/**
contents/game_events/**
contents/admin_controls/*.json
```

Because the app commits to `main` too, run `git pull` before working locally.

## Public access

`--allow-unauthenticated` on the deploy already grants public access; no separate
IAM step is needed (an extra `add-iam-policy-binding` step used to race and fail
with an ETag `ABORTED` error). If access ever has to be granted again:

```bash
gcloud run services add-iam-policy-binding avirta --region=us-central1 --member=allUsers --role=roles/run.invoker
```

## Future: more than one instance

To lift the single-instance pin, make Firestore the source of truth on every
request (read the room at the start, write it with a transaction at the end)
instead of the in-memory copy. See [STATE_MIGRATION_SCOPE.md](STATE_MIGRATION_SCOPE.md).
