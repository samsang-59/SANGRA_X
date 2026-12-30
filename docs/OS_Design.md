# OS Design

How runs share the server: CPU, memory, slots and waiting. All numbers are **assumed** until measured.

**Server assumed:** 4 CPU cores, 8 GB memory. **One server.**

![Slots and queue](os_slots.png)

## 1. Why one server can handle many runs

A run spends most of its time waiting for the AI. While it waits, it uses **no CPU**.

Process states: `Running` → asks AI → `Waiting` → reply arrives → `Ready` → `Running`

| One run (60 sec) | Time |
|---|---|
| Waiting for the AI | 50 sec |
| Running tests (needs a CPU core) | 9 sec |
| Other code work | 1 sec |

## 2. Two limits

| | Run slot | Test slot |
|---|---|---|
| Number | **15** | **3** |
| Meaning | A run is in progress | A test is running now |
| Held for | The whole time it is working | Only while tests run |
| Given back | Finish, pause, fail, cancel | Test ends |

**Why 3 test slots:** 3 of the 4 cores run tests. The 4th serves requests and the other code work. Starting more tests than cores slows all of them and adds context switching.

**Why 15 run slots:**

```
test time available per minute = 3 cores x 60 sec = 180
20 runs need 20 x 9 = 180  -> 100% busy, a delay is never cleared
15 runs need 15 x 9 = 135  ->  75% busy, 45 sec spare as a cushion
```

## 3. Test slots: semaphore

A semaphore starts at 3. A test takes 1 and gives it back. At 0, the next test waits.

```
semaphore.wait()
try {
    start container, run tests
} finally {
    semaphore.signal()     // runs even if something fails
}
```

## 4. Queue

- Limit **50**, counting working and waiting-in-line runs.
- After you reply to a paused run, it goes to the **back** of the line, so new runs are not starved.
- Longest wait with a full line: 35 runs / 15 per minute = 3 batches, about **3 minutes**. A run that pauses 3 times could spend about 12 minutes in line in total.

## 5. Starting the next run: `startNext()`

Called directly (no repeated checking) when:

| Event | Why |
|---|---|
| A run finishes, pauses, fails or is cancelled | A slot is freed |
| A new bug is submitted | Slots may be free and nothing will finish |
| You reply to a paused run | Same reason |
| The server starts | Fill all free slots |

**Race condition:** two calls at once both count 14 working runs and start one each, giving 16. **Fix:** a mutex around count, check and mark.

```
mutex.lock()
try {
    while (working < 15 and a run is queued)
        mark the oldest queued run as "working"
} finally {
    mutex.unlock()
}
// the real work starts after unlocking
```

With more than one server, the database must do this locking (database design).

## 6. Deadlock

A run holds a run slot while it waits for a test slot. No deadlock happens, because a run that is testing needs nothing more to finish, so there is **no circular wait**. Rule: always take the **run slot first, then the test slot**.

## 7. Test container limits

| Limit | Value | Why |
|---|---|---|
| Time | 3 x baseline time, min 30 sec, max 5 min | Stops endless loops without killing healthy slow tests |
| Baseline run (P3) | 5 min. Beyond that, stop with report | No earlier time to compare with |
| CPU | 1 core | One test cannot take every core |
| Memory | 1 GB | 3 x 1 = 3 GB of the 6 GB free. "Out of memory" is reported as such |

Each time tests are run, a new container is created, and it is removed afterwards.

## 8. Server restart

1. **Stop old test containers.** They can still be running.
2. The semaphore starts again at 3.
3. Continue `working` runs from the step after the last completed one.
4. Call `startNext()`.

## 9. To measure during the build

- Real test time and memory use
- Real waiting time for AI replies
- Then recheck 15 run slots and 3 test slots. Projects with long tests lower the capacity: 60-sec tests give only 3 test runs per minute.
