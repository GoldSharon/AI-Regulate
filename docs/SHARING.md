# Share a judge demo without exposing the officer console

**For the submission, share the [hosted judge tour](https://goldsharon.github.io/AI-Regulate/).** It is a static, read-only walkthrough with screenshots and a LangWatch trace explorer. It does not run the AI or accept uploads. Judges can also [browse the images on GitHub](GALLERY.md). For live uploads and decisions, present the local app over screen sharing; keep the officer in control.

## Permanent submission link: GitHub Pages

1. In the public repository, go to **Settings → Pages → Build and deployment**.
2. Choose **Deploy from a branch**, select **main** and **/docs**, and save. Only the reviewed `docs/` directory is published as the site.
3. Wait for the Pages deployment to succeed. Open the URL displayed by GitHub in a signed-out browser. Try **Next**, **Trace explorer**, and a full-size screenshot. The site needs no tokens or backend. See [GitHub’s publishing-source instructions](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).

## Temporary presentation link: zrok

Use this if Pages is unavailable or you want to preview unpublished updates. Install and enable the [zrok v2 CLI](https://netfoundry.io/docs/zrok/getting-started/) on an account you control. From the repository root, in separate terminals:

```sh
python3 -m http.server 8088 --bind 127.0.0.1 --directory docs
```

```sh
zrok2 share public http://127.0.0.1:8088
```

Copy the **HTTPS address printed by zrok** and verify it on another device. Keep both processes running during judging; `Ctrl-C` stops the temporary share. Never put a guessed, expired or `localhost` address in your submission. Do not serve the repository root, which may contain a private `.env`.

**Do not tunnel the running demo UI (`8790`), APIs (`8791`/`8792`), Mailpit (`8025`/`8026`), LangWatch (`5560`) or PostgreSQL.** The UI proxies write endpoints and paid model calls; the local mailbox allows demo sign-off by possession. For judges who must operate a real backend remotely, use a separate synthetic deployment with authenticated access, officer-only authorization, spending/rate limits and isolated storage; do not hand out the shared officer or observability keys.

## Update the tour

Edit `docs/judge/tour.json` for captions; replace images in `docs/judge/screens/` only after checking them for secrets and personal data. The trace explorer consumes the allowlisted, static `docs/judge/trace-receipts.json`. Never copy full raw traces or database snapshots into `docs/`. Run `python3 verification/build_judge_tour.py` from the repository root and commit the generated HTML and gallery. Preview locally with the first command above.
