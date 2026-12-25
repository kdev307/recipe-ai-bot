# RecipeAI task list

## Phase 1: Stabilise (done)

- [x] Fix the search crash and the retired Groq model
- [x] Cut Spoonacular usage to one call for a typical search
- [x] Report quota and outage errors honestly
- [x] Validate messages and stop slow chats blocking others
- [x] Repair setup scripts and README, add automated tests
- [x] Update vulnerable dependencies (`orjson` has no listed fix yet)

## Phase 2: Backend

### Private browser sessions

Chosen over login for now: they close the privacy gap without sign-up, stored emails or passwords.

- [ ] Create a random session ID on first visit, in an `HttpOnly`, `SameSite` cookie (`Secure` in production)
- [ ] Store only a hash of the session ID
- [ ] Expire sessions after 90 days
- [ ] Replace `/conversations/{user_id}` with a route that reads the session, and drop `user_id` from `/chat`
- [ ] Keep the existing `anonymous` chats in the database, but don't show them in new sessions
- [ ] Test that one session can't read another's chats
- [ ] Tell users the limits: chats stay in one browser, are lost if cookies are cleared, and are visible to anyone using that browser profile

### Usage limits (required before a public launch)

Clearing cookies gives a new session, so per-session limits alone are not enough.

- [ ] Rate limit by session and by IP address
- [ ] Add an overall daily cap that protects the Spoonacular quota
- [ ] Cache repeated recipe searches

### Chat

- [ ] Remember earlier messages so follow-ups like "first one" work
- [ ] Save recipe cards so they survive a refresh

## Phase 3: Interface

- [ ] Stream replies
- [ ] Support separate chats
- [ ] Add a retry button
- [ ] Fix reply formatting (Tailwind typography) and nested scrolling
- [ ] Improve the mobile layout
- [ ] Bring back similar recipes, loaded on request

## Later: Login

Build this if we need favourites or meal plans across devices, paid plans, per-person limits, or team-only access.

- [ ] Choose a method (Google sign-in is the likely fit for a team-only app)
- [ ] Link a browser session's existing chats to the account at sign-up
