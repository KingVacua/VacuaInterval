# Runbook: the free hosted gate

The gate runs the repository checks on a free Render instance. It writes one
commit status with the name `vacua/hosted-gate`. It uses no paid minutes.

The checks it runs are in `ops/hosted-gate/render.yaml` and
`ops/hosted-gate/checks/world.py`. You can run the world check by hand:

    python ops/hosted-gate/checks/world.py

## Step 1: deploy the blueprint

1. Open the Render dashboard and choose **New > Blueprint**.
2. Select the `KingVacua/VacuaInterval` repository.
3. Keep the blueprint path `ops/hosted-gate/render.yaml`.
4. Apply the blueprint. Render makes one web service, `vacua-hosted-gate`, on the
   free plan. The Dockerfile path and the health path `/healthz` are already set.
5. Wait until the service shows **Live**. Open `https://<service>.onrender.com/healthz`.
   The page shows `ok`.

## Step 2: set the two secrets

Open the service, then **Environment**. Add both keys. Keep the values out of git.

**GATE_GITHUB_TOKEN**

1. In GitHub open **Settings > Developer settings > Personal access tokens >
   Fine-grained tokens > Generate new token**.
2. Limit it to the `KingVacua/VacuaInterval` repository.
3. Give it **Commit statuses: Read and write**. Metadata read is added for you.
4. Copy the token into the Render key. Save it.

**GATE_WEBHOOK_SECRET**

1. Make a long random string. Use letters and digits only.
2. Paste it into the Render key. Save it. Keep a copy: step 3 needs it.

Render restarts the service with the new keys. Wait for **Live** again.

## Step 3: add the webhook in GitHub

1. In GitHub open the repository, then **Settings > Webhooks > Add webhook**.
2. Payload URL: `https://<service>.onrender.com/webhook`
3. Content type: `application/json`
4. Secret: the same string as `GATE_WEBHOOK_SECRET`.
5. Events: choose **Let me select individual events**. Tick **Pushes** and
   **Pull requests**. Leave the webhook active.
6. Save it. GitHub sends a test ping at once.

## Step 4: confirm the status appears on a commit

1. Open the webhook and its **Recent Deliveries** list. The first delivery is the
   ping. It shows code 200 and the body `pong`. A 401 means the secret does not
   match. A 404 means the path is wrong.
2. Push a commit to `main`. Or open a pull request. Two events the gate accepts
   are a push to a listed branch and a pull request from a branch in this repo.
   Forks are ignored.
3. Open the commit page in GitHub. A check named `vacua/hosted-gate` appears. It
   starts as **pending** and ends as **success** or **failure**.
4. Read the text next to the name. A pass reads like
   `[gate-v2] 4 command(s) passed`. A commit without the world package reads like
   `[gate-v2] 2 command(s) passed, 2 skipped (path absent at this commit)`.
5. You can also read the status with the API:

        curl -s -H "Authorization: Bearer <token>" \
          https://api.github.com/repos/KingVacua/VacuaInterval/commits/<sha>/statuses

## When something looks wrong

- **No status at all.** Open **Recent Deliveries** and look at the last delivery.
  A redelivery is safe: the gate drops a delivery it has already seen.
- **The first run of the day is slow.** A free instance sleeps when it is idle.
  The gate writes **pending** as soon as it starts, so the status tells you the
  service is awake.
- **A status is missing on an older commit.** The gate sweeps every 10 minutes
  and writes a status that is missing or older than 30 minutes. It also repairs a
  status that was written by an older gate build.
- **The check fails and you want the reason.** The status text names the failing
  command. Run `python ops/hosted-gate/checks/world.py` on your machine to see the
  full output.

## Limits

- The gate judges only the commits it receives. It does not replace a local run.
  Run the world check before you push.
- A fork pull request is never gated.
- The free instance has 512 MB of memory. The world tests take a few seconds and
  fit easily.
