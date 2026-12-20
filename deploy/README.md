# Host the FocusFlow reviewer demo

Run this stack on a Linux VM with Docker and Docker Compose. The public HTTPS hostname serves both the built frontend and its API. Ollama runs on the VM and stays private. SQLite and the downloaded model each have a persistent volume. Use a fresh demo database with fictional data.

An OCI Ampere A1 Always Free VM is one option with no compute charge if capacity is available and you stay within the free allocation. Oracle may reclaim idle instances. Check the Console estimate before provisioning and review the [Always Free terms](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm).

## Start on the VM

1. Point a public DNS hostname at the VM's public IP. If you do not own a domain, a [free Duck DNS subdomain](https://www.duckdns.org/about.jsp) can point at the VM. Permit inbound TCP 80 and 443 in the cloud and OS firewalls. Restrict SSH to your own access. Do not open ports 8000 or 11434. Caddy handles certificate issuance for the hostname.
2. From the repository's `deploy/` directory, copy `.env.example` to `.env`. Set the hostname and a new secret from `openssl rand -hex 32`. Keep this file private.
3. Run:

   ```sh
   docker compose up -d --build
   docker compose exec ollama ollama pull qwen2.5:3b
   docker compose ps
   docker compose logs --tail=50 api web
   ```

## Create a reviewer account

Public registration is blocked at the proxy. From the VM, run this command and enter a dedicated email and strong password at the prompts. It calls the normal registration API inside the private container network.

```sh
docker compose exec api python -c 'import getpass, httpx; email = input("Reviewer email: "); password = getpass.getpass("Reviewer password: "); response = httpx.post("http://127.0.0.1:8000/api/auth/register", json={"name": "FocusFlow Reviewer", "email": email, "password": password}); response.raise_for_status(); print("Reviewer account created.")'
```

Sign in at the HTTPS URL and add fictional example tasks if desired. Share reviewer credentials privately. Keep your personal database and project report on your laptop.

## Verify before sharing

- Open `https://YOUR_HOST/api/health` and check for a healthy response.
- In a signed-out browser on another device, open the app and sign in as the reviewer. Under **AI Notes**, try **“Review the database chapter for 40 minutes, then draft the results discussion for 60 minutes.”** Verify actual suggestions appear before approving them.
- Confirm a schedule, reload, and verify the saved schedule persists. Check the link with the laptop off.
- If AI extraction times out, check the model is installed with `docker compose exec ollama ollama list` and inspect Ollama logs. Test response time on the actual VM before sharing.

Stopping the stack does not remove its volumes. Avoid `docker compose down -v` unless you intend to erase the database, model cache, and certificate state.
