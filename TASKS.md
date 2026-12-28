# RecipeAI task list

## Phase 1: Stabilise (done)

- [x] Fix the search crash and the retired Groq model
- [x] Cut Spoonacular usage to one call for a typical search
- [x] Report quota and outage errors honestly
- [x] Validate messages and stop slow chats blocking others
- [x] Repair setup scripts and README, add automated tests
- [x] Update vulnerable dependencies (`orjson` has no listed fix yet)

## Phase 2: Backend (done)

### Private browser sessions

Chosen over login for now: they close the privacy gap without sign-up, stored emails or passwords.

- [x] Create a random session ID on first visit, in an `HttpOnly`, `SameSite` cookie (`Secure` in production)
- [x] Store only a hash of the session ID
- [x] Expire sessions after 90 days
- [x] Replace `/conversations/{user_id}` with a route that reads the session, and drop `user_id` from `/chat`
- [x] Keep the existing `anonymous` chats in the database, but don't show them in new sessions
- [x] Test that one session can't read another's chats
- [x] Tell users the limits: chats stay in one browser, are lost if cookies are cleared, and are visible to anyone using that browser profile

### Usage limits (required before a public launch)

Clearing cookies gives a new session, so per-session limits alone are not enough.

- [x] Rate limit by session and by IP address
- [x] Add an overall daily cap that protects the Spoonacular quota
- [x] Cache repeated recipe searches (off by default: Spoonacular requires written permission)

### Chat

- [x] Remember earlier messages so follow-ups like "first one" work
- [x] Write a clearly labelled AI recipe when Spoonacular has no match or its quota runs out
- [x] Save recipe cards so they survive a refresh (ID, title and image only, as the terms require; details load on request)

## Phase 3: Interface (done)

- [x] Redesign the app around food: ingredient picker, order-slip messages, cookable recipe cards
- [x] Stream replies
- [x] Support separate chats
- [x] Add a retry button
- [x] Fix reply formatting (Tailwind typography) and nested scrolling
- [x] Improve the mobile layout
- [x] Bring back similar recipes, loaded on request

## Phase 4: Fixes (done)

- [x] Remember allergies, exclusions and diet, filter searches by them and check every recipe's ingredients
- [x] Ask the user to retry when planning fails, so a new allergy isn't missed
- [x] Ask which recipe is meant when a follow-up is unclear
- [x] Send comma-separated ingredients to Spoonacular's ingredient search
- [x] Retry rate-limited calls once, and use a labelled AI recipe for quota, timeout and server errors
- [x] Cap the wait for a Spoonacular request
- [x] Send the Spoonacular key in the `x-api-key` header

## Phase 5: Login (done)

- [x] Choose a method: optional Google sign-in
- [x] Link a browser session's existing chats and limits to the account at sign-in
- [x] Share chats and limits between devices
- [x] Sign-out and account deletion

## Phase 6: Voice (done)

- [x] Speak a message with the browser's speech recognition, and never send it automatically
- [x] Read recipe steps aloud in order, moving on automatically, with previous, repeat, next and stop
- [x] Make the controls work by keyboard and with screen readers
- [x] Test with fake speech APIs, including unsupported browsers and denied permission
