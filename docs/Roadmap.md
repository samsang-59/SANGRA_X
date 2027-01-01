# Roadmap: feature by feature

Tick a box (`[x]`) when it is done. Finish one feature, debug it, then start the next.

## How each feature goes

```
repository (SQL) -> service (logic) -> agent, if any -> route -> tests pass -> screen -> debug
```

- **Debug:** try to break it, guess what will happen, then check.

The steps inside each feature are a first plan. We adjust them when we reach the feature.

---

## Stage 1: the core fix flow (one user)

### Feature 1: Submit a bug  (done)
- [x] Project setup and tests
- [x] Python and Docker checked
- [x] Install packages
- [x] Start the database
- [x] Repository: `get_open_run`, `create_run`, `delete_run`
- [x] Service: `submit_bug` (open run check, safe unzip, Maven check, save run, move files)
- [x] All tests pass
- [x] Screen: upload a ZIP and write the bug
- [x] Debug: bad ZIP, huge upload, double submit, database off

**Done when:** an uploaded Maven project is saved as a `queued` run.

### Feature 2: Agent search  (in progress)
- [x] Get the AI provider keys (Gemini, Groq, OpenRouter)
- [x] One AI call with fallback, saved in `ai_calls`
- [x] 30-call and searcher limits
- [x] Searcher: finds file, function, line, reason; saved in `search_list`
- [x] Cancel a waiting run (`POST /runs/{id}/cancel`); stopping a working run comes in Feature 8
- [x] Run in the background, save steps, continue after a server restart
- [ ] Live steps with SSE
- [ ] Screen: live steps
- [ ] Debug: provider down, wrong file name from AI, browser closed, server restart

**Done when:** the screen shows the suspicious place for a bug you planted.

### Feature 3: Bug test
- [ ] Run Maven tests in a container (time, CPU, memory limits)
- [ ] Baseline: run the existing tests
- [ ] Test writer writes the bug test
- [ ] Approve or reject the test
- [ ] Run it on the old code; judge the result, you decide
- [ ] Ask for more details when the bug cannot be reproduced
- [ ] Screen: test, result, buttons
- [ ] Debug: test with an endless loop, test that does not compile, old tab approving

**Done when:** an approved test fails on the old code for the right reason.

### Feature 4: Fix
- [ ] Find callers of the changed function
- [ ] Fixer works on a copy of the clean code
- [ ] Run all tests, compare with the baseline
- [ ] Approve, reject or edit the fix
- [ ] Use your own test
- [ ] Screen: old and new lines, test results
- [ ] Debug: fix breaks another test, crash while saving, double click on Approve

**Done when:** you approve a fix that passes the bug test.

### Feature 5: Report and deliver
- [ ] Download the changed files
- [ ] Download the record
- [ ] "Still not fixed"
- [ ] Finish session: delete folder and run
- [ ] Screen: delivery and finish
- [ ] Debug: download after finish, "Still not fixed" near the AI call limit

**Done when:** one bug goes from upload to finish.

---

## Stage 2: many users

### Feature 6: Sign up and login
- [ ] Sign up, login, logout, password hashing
- [ ] Signed token replaces the temporary user
- [ ] Ownership check on every run request
- [ ] Login limits (5 per email and IP, 10 per IP)
- [ ] Screen: sign up and login
- [ ] Debug: another user's run id, many wrong passwords, expired token

**Done when:** two users cannot see each other's runs.

### Feature 7: Queue
- [ ] Limit of 50 runs
- [ ] 15 run slots and 3 test slots
- [ ] Start the next waiting run safely
- [ ] Screen: waiting position
- [ ] Debug: many runs at once, a test that crashes while holding a slot

**Done when:** extra runs wait and start by themselves.

### Feature 8: Pause, resume and cancel
- [ ] A waiting run frees its slot and goes to the back on reply
- [ ] Continue after a server restart (at most 2 times)
- [ ] 4-hour expiry and background cleanup
- [ ] Cancel: stop work, delete folder and run
- [ ] Screen: cancel and time left
- [ ] Debug: restart in the middle, cancel during a test, reply after expiry

**Done when:** a restart or a late reply leaves nothing broken.

---

## Stage 3: more ways in and out

### Feature 9: GitHub link
- [ ] Take a repository link
- [ ] Download or view the result
- [ ] Screen and debug

### Feature 10: Terminal client
- [ ] Same backend, token in a header
- [ ] Apply changes only if you say yes; save `.fixed` files if you edited them
- [ ] Debug

### Feature 11: Pull request
- [ ] Open a pull request with the fix
- [ ] Debug

---

## Before calling it finished
- [ ] Evaluation set: planted bugs, count how many are fixed, on each AI provider
- [ ] The screen says the code is sent to AI providers
