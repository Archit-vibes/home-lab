# Connecting Jarvis to your Google Calendar and Gmail

Google pages checked: **27 December 2026**. Archit followed these steps with a real account on 29 December
2026: signing in, reading the calendar and reading unread mail worked. Adding an event has only been tried on a mock. Button names in Google's console change; if a step
does not match, the linked page is the authority. It takes about ten minutes and costs nothing.

## What you are agreeing to

Jarvis asks for two permissions and no others:

| Permission | What it lets Jarvis do |
| --- | --- |
| `calendar.events` | Read your events and add one. Google's wording is "view and edit events on all your calendars"; Jarvis has no code that changes or deletes an event. |
| `gmail.metadata` | See labels and headers (sender, subject). Not the body of any mail, and it cannot send or change anything. |

## How long the sign-in lasts

With a **Personal mode** project (below) there is no fixed expiry: Google says Personal mode apps are not subject to
the "7-day test user token expiration", need no verification and show no "unverified app" screen
([Audience](https://support.google.com/cloud/answer/15549945),
[Get started](https://support.google.com/cloud/answer/15544987)). An ordinary external project left in "Testing"
would have to be signed in again **every 7 days**, which is why it is not used.

It can still stop working if you remove Jarvis's access, do not use it for six months, change your Google password
(because it includes a Gmail permission), or sign in very many times with the same client
([refresh token expiry](https://developers.google.com/identity/protocols/oauth2#expiration)). Jarvis then says
"Sign in to Google again" and you repeat part C.

## Before you start

- Jarvis is installed on the laptop and `docker compose up -d --wait` works.
- You know which Google Account holds your calendar and mail. **Create the project while signed in to that account**:
  a Personal mode project can only ever be used by the account that made it.
- A work or school account may need its administrator to allow these permissions.

## A. Create the project and client in the Google Cloud console

A "project" is only a container for Jarvis's Google settings. No card or billing is needed for this.

1. In a browser, sign in to the right Google Account.
2. Open <https://console.cloud.google.com/auth/overview/personal> (Google's Personal mode quick setup, linked from
   [Get started](https://support.google.com/cloud/answer/15544987#personal-mode-onboarding)).
3. Choose an existing Personal mode project, or let the page create one. **This choice cannot be changed later.** A
   project that already exists in another mode cannot be turned into a Personal one.
4. Application type: **Desktop app**. Give it a name such as `Jarvis`. Leave the "AI-powered agent" box unticked.
5. Accept the terms and click **Continue**.
6. In the "OAuth client created" dialog copy the **Client ID** and **Client secret** now, or download the file: the
   secret is not shown again. Treat both like a password. Do not paste them into a chat, an email or git.
7. Turn on the two APIs, with the same project selected at the top of the page
   ([enable APIs](https://developers.google.com/workspace/guides/enable-apis)):
   - [Enable Gmail API](https://console.cloud.google.com/apis/enableflow;apiid=gmail.googleapis.com)
   - [Enable Calendar API](https://console.cloud.google.com/apis/enableflow;apiid=calendar-json.googleapis.com)

## B. Give the client to Jarvis

8. On the laptop, in the Jarvis folder, create `.env` if it is not there (`cp .env.example .env`).
9. Open `.env` in a text editor and fill in these two lines, then save:

   ```text
   JARVIS_GOOGLE_CLIENT_ID=
   JARVIS_GOOGLE_CLIENT_SECRET=
   ```

   `.env` is ignored by git. If you downloaded the file in step 6, delete it once the two values are copied.
10. Restart Jarvis so that it reads them: `docker compose up -d --wait`.

## C. Sign in once

The browser must reach port 8765 **of the machine running Jarvis**.

- Working at the laptop itself: nothing extra to do.
- Working from another computer: first run `ssh -L 8765:127.0.0.1:8765 <your-user>@<the-laptop>` there and leave it
  open.

11. In the Jarvis folder on the laptop run:

    ```bash
    docker compose run --rm -p 127.0.0.1:8765:8765 jarvis python -m integrations.google.signin
    ```

    Type `-p 127.0.0.1:8765:8765` exactly: it keeps the port closed to your network.
12. It prints a long address. Open it in the browser, choose the account from step 1, and **allow both** permissions.
    If you allow only one, nothing is saved.
13. The browser shows "Google has answered" and the terminal shows "Signed in to Google." The command waits ten
    minutes; if it gives up, run it again.

The sign-in is kept in `google_token.json` in Jarvis's data volume, readable only by the app. It is not in the
database or in backups, so after restoring onto a new machine repeat part C.

## D. Check it

14. In Jarvis say or type `what's on my calendar today`, then `read my unread mail`.
15. To try adding: `add test event tomorrow at 5 pm`, answer **yes**, and delete it in Google Calendar afterwards.

## Adding another account

One Google account per sign-in, each with **its own project and client**: a Personal mode project only serves the
account that made it. A work or school account may be blocked by its administrator, and Jarvis cannot get round that.

1. Do this on the machine running Jarvis (or through `ssh -L 8000:127.0.0.1:8000 you@the-laptop`, then open
   <http://localhost:8000>). Google cannot send the browser back to any other address.
2. In the browser, sign in to the Google account you are adding, and do steps 2 to 7 of part A with it.
3. In Jarvis open **Accounts**. If you already have the account from `.env`, it is listed first as `main`: rename it
   there if you like. No new sign-in is needed for it.
4. Under **Add an account** give a name (`college`), other spoken names if you want (`second`), the client ID and the
   client secret, and press **Add**.
5. Press **Sign in with Google** on it, choose that account and allow both permissions. Then **Back to Jarvis**.

The command line works too, after adding the account on the page:
`docker compose run --rm -p 127.0.0.1:8765:8765 jarvis python -m integrations.google.signin college`.

What to say (no name means the default account, which you choose on the page):

- `read my college mail`, `read all my mail`
- `what's on my college calendar today` (or `tomorrow`)
- `add exam on Monday at 5 pm to college`, or `add exam to college on Monday at 5 pm`

A title may hold "to": `add talk to mum on Monday at 5 pm` is an event called "talk to mum". But if the words after
"to" are an account's name, they mean the account; the yes or no question shows which was understood.

The client secrets and sign-ins are private files in Jarvis's data volume, not in the database or its backups. After
restoring onto a new machine, add the accounts again.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| "calendar is not set up yet: … missing" | Steps 9 and 10. |
| "Google is not signed in yet" or "Sign in to Google again" | Part C. |
| "Google sign-in failed: check the Google client ID and secret" | Copy both again (step 9), then step 10. |
| "Google refused that request (error 403)" | Step 7: an API is not on, or the wrong project. |
| `client_user_mismatch` in the browser | You chose a different account from the one that made the project. |
| "Port 8765 is in use" | Stop the other sign-in command, then try again. |

## Disconnecting

Remove Jarvis at <https://myaccount.google.com/linkedapps> ("Access to your Google Account", choose it, "See
details", "Remove access"; [Google's page](https://support.google.com/accounts/answer/13533235)). Then delete the
local file: `docker compose exec jarvis rm /data/google_token.json`.

## Why this scope can list unread mail (R-204)

`messages.list` accepts `gmail.metadata` but not its `q` search parameter; `labelIds` carries no such limit
([users.messages.list](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list),
checked 27 December 2026). Jarvis sends:

- `GET /gmail/v1/users/me/labels/INBOX` for the total (`messagesUnread`)
- `GET /gmail/v1/users/me/messages?labelIds=INBOX&labelIds=UNREAD&maxResults=5`
- `GET /gmail/v1/users/me/messages/{id}?format=metadata&metadataHeaders=From&metadataHeaders=Subject`

Google lists `gmail.metadata` as a restricted scope. It works in Personal mode (Archit, real account, 29 December
2026).
